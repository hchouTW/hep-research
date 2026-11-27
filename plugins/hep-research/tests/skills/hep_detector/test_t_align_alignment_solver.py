"""T-ALIGN: alignment_solver.py against the Tool hooks of in-situ-alignment-and-momentum-scale.md.

All inputs are SYNTHETIC toys built here (no qualifying alignment dataset exists in the run's benchmarks), so every
run passes --status synthetic (the example-input test also runs without it and checks the sticky-label rule: a
synthetic input stays synthetic under any --status, an upgrading --status is rejected). The oracles do not import
the module under test: the geometries, the injected deformations and the expected mode structure are derived in this
file from the track model, and the solver runs as a subprocess (each call with a timeout).

Toy barrel (narrow staves, cylindrical first-order hit model): 4 layers at r = 50, 90, 140, 200 mm with 8, 12, 16,
22 staves (phi offsets staggered so that tracks link staves), |z| < 300 mm. Each stave has a tangential shift u (um),
a rotation gamma about its radial axis (urad; u_hit = 1e-3 gamma z, z in mm) and a z shift w (um); the rigid-body
correction of the page's relation 2 to first order, with the z effect of gamma dropped (narrow staves). Tracks from
the nominal vertex have local parameters d0, phi0, k, z0, cot(theta): the rphi residual is d0 + phi0 r/R0 + k (r/R0)^2
and the z residual z0 + cot r/R0 (R0 = 100 mm). Derived before the first run, the modes the residuals of such tracks
cannot see are those a helix absorbs exactly (u in span{1, r, r^2}, gamma in span{1, r}, w in span{1, r}): the
global gauges (rotation about z, z translation; the x, y translations and the x, y rotations are near-gauges) and the
declared weak modes twist (gamma = tau r, i.e. dphi = tau z), curl (u ~ r^2, a curvature offset), d0-shift (u const),
tilt (gamma const) and telescope (w ~ r); the page's sagitta and skew are declared as well (they are only weak here,
broken by the stave staggering, and are not expected below the threshold). Declared: tolerances 20 um and 20 urad,
threshold fraction 1e-8, overlap cut 0.9.

Controls (page Tool hooks):
- negative: gauges fixed, injected twist, residuals of vertex tracks only -> unconstrained-mode naming twist, the
  twist not absorbed in the corrections, no flag outside the declared list;
- positive 1: injected rigid misalignment outside the gauges and the declared list -> converged, flags on declared
  modes only (twist among them), whitened pulls of mean 0 and width 1 within 4 standard errors;
- positive 2: Z-mass pairs sharing a vertex added, twist injected at >= 5 sigma -> recovered within 2 sigma, finite
  uncertainty (unbounded in control 1), eigenvalue above the threshold, converged without the twist flag, the
  remaining exact nulls still flagged, every declared mode flagged exactly when its eigenvalue (Rayleigh quotient)
  is below the threshold fraction, no undeclared flag, the constraint reported;
- gauges left free -> an undeclared flag, never converged alone;
- muon chambers aligned to extrapolated inner-tracker tracks (priors with scattering-widened errors) -> converged,
  no flag, pulls N(0, 1); the same chambers without the link -> the chamber-system frame flagged (undeclared);
- straight-track telescope (FXT/SPC convention of the page): one reference plane leaves shear and z scale flagged; a
  zero-mean-shear constraint alone leaves the z scale; both constraints, or a second reference plane, fix them;
- tolerance scaling: expressing z shifts in mm instead of um leaves the spectrum and the flags unchanged;
- not-converged: a correction beyond the declared linear range; a group whose local matrix is singular;
- inject subcommand: weak-mode injection on the pair sample recovers the twist; on the residual-only sample it is
  flagged and not recovered;
- rejected (exit 2, with "error"): missing tolerances, threshold fraction or overlap cut (no defaults for declared
  quantities); a sigma whose 1/sigma^2 overflows; residuals and derivatives that overflow the reduced system;
- example subcommand: the written synthetic telescope input solves converged, shifts recovered within 4 sigma;
  the written file carries status_label, status_labels and not_observed.
- InputLabelRule: each case of the Stage D input-label rule (run statuses mapped by core.status.artifact_labels,
  rejections as JSON, --status projection kept, label keys case-insensitive, a not-converged run labelled failed
  even after --status observed, inject output synthetic unless the amplitude is 0 and no noise seed is given),
  every written file read back.
"""
import ast
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover - numpy is in requirements-core.txt
    np = None

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "skills" / "hep-detector" / "scripts" / "alignment_solver.py"
ENV = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")

# ---- toy barrel -----------------------------------------------------------------------------------------------
RADII = [50.0, 90.0, 140.0, 200.0]
NSTAVE = [8, 12, 16, 22]
OFFSET = [0.0, 0.31, 0.17, 0.43]
HALF_Z, R0 = 300.0, 100.0
SIG_U, SIG_Z = 15.0, 30.0
TOL = {"shift": 20.0, "rotation": 20.0}
FRAC, CUT = 1e-8, 0.9
B_FIELD, MZ, SIG_M = 4.0, 91.19, 2.5
DECLARED = ("twist", "curl", "d0-shift", "tilt", "telescope", "sagitta", "skew")
EXACT_NULLS = {"twist", "curl", "d0-shift", "tilt", "telescope"}


def staves():
    return [(l, s, r, 2 * math.pi * (s + 0.5 + OFFSET[l]) / n)
            for l, (r, n) in enumerate(zip(RADII, NSTAVE)) for s in range(n)]


def stave_of(l, phi):
    n = NSTAVE[l]
    return int(math.floor((phi % (2 * math.pi)) * n / (2 * math.pi) - OFFSET[l])) % n


def pname(l, s, d):
    return f"L{l}S{s:02d}.{d}"


def barrel_parameters():
    return [{"name": pname(l, s, d), "element": f"L{l}S{s:02d}", "dof": d, "type": t}
            for l, s, r, phi in staves() for d, t in (("u", "shift"), ("gamma", "rotation"), ("w", "shift"))]


def barrel_modes():
    """Gauge vectors and declared weak modes, {param: coefficient} in parameter units."""
    g = {k: {} for k in ("tx", "ty", "tz", "rz", "rx", "ry")}
    m = {k: {} for k in DECLARED}
    for l, s, r, phi in staves():
        u, ga, w = pname(l, s, "u"), pname(l, s, "gamma"), pname(l, s, "w")
        g["tx"][u], g["ty"][u], g["tz"][w], g["rz"][u] = -math.sin(phi), math.cos(phi), 1.0, r / R0
        # rotation about x (y): w = 1e-3 r sin(phi) per urad, u_hit = -z alpha cos(phi) -> gamma = -alpha cos(phi)
        g["rx"][w], g["rx"][ga] = r * math.sin(phi) / R0, -math.cos(phi) * 1e3 / R0
        g["ry"][w], g["ry"][ga] = -r * math.cos(phi) / R0, -math.sin(phi) * 1e3 / R0
        m["twist"][ga] = r / R0
        m["curl"][u] = (r / R0) ** 2
        m["d0-shift"][u] = 1.0
        m["tilt"][ga] = 1.0
        m["telescope"][w] = r / R0
        m["sagitta"][u] = (r / R0) * math.cos(phi)
        m["skew"][w] = math.sin(phi)
    return g, m


def _hits(phi, cot, z0):
    out = []
    for l, r in enumerate(RADII):
        z = z0 + r * cot
        if abs(z) > HALF_Z:
            return None
        out.append((l, stave_of(l, phi), r, z))
    return out


def _rows(hits, li, nl, phi, vertex):
    rows = []
    for l, s, r, z in hits:
        a = [0.0] * nl
        if vertex:
            a[li["vx"]], a[li["vy"]] = -math.sin(phi), math.cos(phi)
        else:
            a[li["d0"]] = 1.0
        a[li["phi0"]], a[li["k"]] = r / R0, (r / R0) ** 2
        rows.append({"sigma": SIG_U, "local": a, "global": {pname(l, s, "u"): 1.0, pname(l, s, "gamma"): 1e-3 * z}})
        b = [0.0] * nl
        b[li["z0"]], b[li["c"]] = 1.0, r / R0
        rows.append({"sigma": SIG_Z, "local": b, "global": {pname(l, s, "w"): 1.0}})
    return rows


def barrel(seed, n_tracks=1500, truth=None, n_pairs=0, gauges=True):
    """A barrel input: residuals = G . truth + Gaussian noise (residuals taken about the true tracks)."""
    rng = np.random.default_rng(seed)
    g, m = barrel_modes()
    groups = []
    while len(groups) < n_tracks:
        phi, cot, z0 = rng.uniform(0, 2 * math.pi), rng.uniform(-1.2, 1.2), rng.normal(0, 40)
        h = _hits(phi, cot, z0)
        if h is not None:
            groups.append({"id": f"t{len(groups)}", "kind": "track", "n_local": 5,
                           "measurements": _rows(h, {"d0": 0, "phi0": 1, "k": 2, "z0": 3, "c": 4}, 5, phi, False)})
    dqpt_dk = 2.0 / (0.3 * B_FIELD * R0 ** 2)  # d(q/pT)/dk, GeV^-1 per um of k (k: rphi um at R0 from curvature)
    npair = 0
    while npair < n_pairs:
        phi1 = rng.uniform(0, 2 * math.pi)
        phi2 = phi1 + math.pi + rng.normal(0, 0.3)
        c1, c2, z0 = rng.uniform(-1.2, 1.2), rng.uniform(-1.2, 1.2), rng.normal(0, 40)
        h1, h2 = _hits(phi1, c1, z0), _hits(phi2, c2, z0)
        if h1 is None or h2 is None:
            continue
        pt1, pt2 = rng.uniform(30, 55), rng.uniform(30, 55)
        q1 = 1.0 if rng.uniform() < 0.5 else -1.0
        rows = (_rows(h1, {"vx": 0, "vy": 1, "z0": 2, "phi0": 3, "k": 4, "c": 5}, 9, phi1, True)
                + _rows(h2, {"vx": 0, "vy": 1, "z0": 2, "phi0": 6, "k": 7, "c": 8}, 9, phi2, True))
        mass = [0.0] * 9  # dm/dk_i = (m/2) d ln p_i/dk_i, with d ln pT/d(q/pT) = -q pT
        mass[4] = -(MZ / 2) * q1 * pt1 * dqpt_dk
        mass[7] = (MZ / 2) * q1 * pt2 * dqpt_dk
        rows.append({"sigma": SIG_M, "local": mass, "global": {}})
        groups.append({"id": f"z{npair}", "kind": "resonance-pair", "n_local": 9, "measurements": rows})
        npair += 1
    truth = truth or {}
    for gr in groups:
        for row in gr["measurements"]:
            row["residual"] = sum(d * truth.get(p, 0.0) for p, d in row["global"].items()) + rng.normal(0, row["sigma"])
    return {"parameters": barrel_parameters(), "tolerances": TOL, "threshold_fraction": FRAC, "overlap_cut": CUT,
            "declared_modes": [{"name": k, "vector": m[k]} for k in DECLARED], "groups": groups,
            "constraints": [{"name": f"zero-mean {k}", "coefficients": v, "value": 0.0} for k, v in g.items()]
            if gauges else []}


def vec(d, names):
    v = np.zeros(len(names))
    idx = {n: i for i, n in enumerate(names)}
    for k, c in d.items():
        v[idx[k]] = c
    return v


def corrections_vector(out, names):
    flat = {c["parameter"]: c for dd in out["corrections"].values() for c in dd.values()}
    return np.array([flat[n]["value"] for n in names]), np.array([flat[n]["sigma"] for n in names])


def whitened(out, truth_vec):
    """Pulls of the recovered minus injected values, decorrelated with the reported covariance."""
    cov = np.array(out["covariance"]["matrix"])
    x, _ = corrections_vector(out, out["covariance"]["parameters"])
    s, U = np.linalg.eigh(cov)
    keep = s > 1e-9 * s.max()
    return (U[:, keep].T @ (x - truth_vec)) / np.sqrt(s[keep])


# ---- toy muon chambers ------------------------------------------------------------------------------------------
STATIONS, NSEC = [4500.0, 6000.0, 7500.0], 12
SIG_CHAMBER = 250.0  # chamber hit error, widened by scattering in the absorbers (um)
SIG_A, SIG_B = 600.0, 400.0  # extrapolated inner-track position (um) and direction (um per 1000 mm) errors


def chambers(seed, n_tracks=1200, truth=None, linked=True):
    rng = np.random.default_rng(seed)
    params = [{"name": f"S{k}C{c:02d}.u", "element": f"S{k}C{c:02d}", "dof": "u", "type": "shift"}
              for k in range(len(STATIONS)) for c in range(NSEC)]
    truth = truth or {}
    groups = []
    for t in range(n_tracks):
        sec = int(rng.integers(NSEC))
        rows = [{"sigma": SIG_CHAMBER, "local": [1.0, (R - STATIONS[0]) / 1000.0], "global": {f"S{k}C{sec:02d}.u": 1.0}}
                for k, R in enumerate(STATIONS)]
        if linked:  # the inner-tracker extrapolation as priors on the local parameters
            rows += [{"sigma": SIG_A, "local": [1.0, 0.0], "global": {}},
                     {"sigma": SIG_B, "local": [0.0, 1.0], "global": {}}]
        for row in rows:
            row["residual"] = sum(d * truth.get(p, 0.0) for p, d in row["global"].items()) + rng.normal(0, row["sigma"])
        groups.append({"id": f"m{t}", "kind": "inner-track-link" if linked else "track", "n_local": 2,
                       "measurements": rows})
    return {"parameters": params, "tolerances": {"shift": 200.0}, "threshold_fraction": FRAC, "overlap_cut": CUT,
            "declared_modes": [], "constraints": [], "groups": groups}


# ---- toy telescope ----------------------------------------------------------------------------------------------
PLANES = [0.0, 150.0, 300.0, 450.0, 600.0, 750.0]
SIG_X = 5.0


def telescope(seed, n_tracks=800, truth=None, second_reference=False, zero_mean=(), dz_unit_mm=False):
    rng = np.random.default_rng(seed)
    zs = 1e-3 if dz_unit_mm else 1.0  # dz expressed in mm: derivative x1000, tolerance /1000
    params = []
    for p, z in enumerate(PLANES):
        fixed = p == 0 or (second_reference and p == len(PLANES) - 1)
        params.append({"name": f"P{p}.dx", "element": f"P{p}", "dof": "dx", "type": "shift", "fixed": fixed})
        params.append({"name": f"P{p}.dz", "element": f"P{p}", "dof": "dz", "type": "zshift", "fixed": fixed})
    zbar = sum(PLANES) / len(PLANES)
    shear = {f"P{p}.dx": z - zbar for p, z in enumerate(PLANES)}
    zscale = {f"P{p}.dz": (z - zbar) * zs for p, z in enumerate(PLANES)}
    truth = truth or {}
    groups = []
    for t in range(n_tracks):
        slope = rng.uniform(-0.05, 0.05)
        rows = [{"sigma": SIG_X, "local": [1.0, z / 1000.0],
                 "global": {f"P{p}.dx": 1.0, f"P{p}.dz": slope / zs}} for p, z in enumerate(PLANES)]
        for row in rows:  # relation 3: residual = dx + dz tan(theta)
            row["residual"] = sum(d * truth.get(q, 0.0) for q, d in row["global"].items()) + rng.normal(0, SIG_X)
        groups.append({"id": f"b{t}", "kind": "track", "n_local": 2, "measurements": rows})
    cons = []
    if "shear" in zero_mean:
        cons.append({"name": "zero-mean shear", "coefficients": shear, "value": 0.0})
    if "zscale" in zero_mean:
        cons.append({"name": "zero-mean z scale", "coefficients": zscale, "value": 0.0})
    return {"parameters": params, "tolerances": {"shift": 10.0, "zshift": 100.0 * zs}, "threshold_fraction": FRAC,
            "overlap_cut": CUT, "constraints": cons, "groups": groups,
            # the modes the reference plane at z = 0 leaves free: dx = s z and dz = e z
            "declared_modes": [{"name": "shear", "vector": {f"P{p}.dx": z for p, z in enumerate(PLANES) if p}},
                               {"name": "z-scale", "vector": {f"P{p}.dz": z * zs for p, z in enumerate(PLANES) if p}}]}


# ---- runner -----------------------------------------------------------------------------------------------------
def run(doc, *args, cmd="solve", status=("--status", "synthetic")):
    base = os.environ.get("TMPDIR") or None
    with tempfile.TemporaryDirectory(dir=base) as tmp_dir:
        path = Path(tmp_dir) / "align.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        p = subprocess.run([sys.executable, "-B", str(TOOL), cmd, "--input", str(path), *status,
                            *map(str, args)], capture_output=True, text=True, timeout=600, env=ENV)
    return p.returncode, json.loads(p.stdout) if p.stdout.strip().startswith("{") else {"stdout": p.stdout,
                                                                                         "stderr": p.stderr}


def mode(out, name):
    return next(m for m in out["declared_modes"] if m["name"] == name)


@unittest.skipIf(np is None, "numpy missing")
class BarrelControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names = [p["name"] for p in barrel_parameters()]
        g, m = barrel_modes()
        cls.twist = vec(m["twist"], cls.names)
        basis = [vec(v, cls.names) for v in list(g.values()) + [m[k] for k in DECLARED]]
        cls.Q = np.linalg.qr(np.array([b / np.linalg.norm(b) for b in basis]).T)[0]
        cls.tau = 400.0  # twist amplitude (multiples of gamma = r/R0 urad), >= 5 sigma of control 2 (checked)
        cls.neg = run(barrel(1, truth=dict(zip(cls.names, cls.tau * cls.twist))))

    def test_negative_control_flags_twist_and_does_not_absorb_it(self):
        code, out = self.neg
        self.assertEqual(code, 0, out)
        self.assertEqual(out["status"], "converged")
        self.assertIn("unconstrained-mode", out["flags"])
        self.assertIn("twist", out["unconstrained_modes"])
        self.assertTrue(set(out["unconstrained_modes"]) <= set(DECLARED), out["unconstrained_modes"])
        self.assertEqual(out["undeclared_flagged"], 0)
        self.assertEqual(set(out["unconstrained_modes"]), EXACT_NULLS)
        self.assertIsNone(mode(out, "twist")["amplitude_sigma"])
        x, _ = corrections_vector(out, self.names)  # the twist content of the corrections, fitted here
        self.assertLess(abs(x @ self.twist / (self.twist @ self.twist)), 0.02 * self.tau)
        self.assertEqual(out["status_label"], "synthetic")
        self.assertEqual(out["spectrum"]["threshold_fraction"], FRAC)

    def test_positive_control_1_rigid_misalignment_pulls(self):
        z = []
        for seed in range(4):
            rng = np.random.default_rng(100 + seed)
            u = rng.normal(0, 1, len(self.names))
            delta = 60.0 * (u - self.Q @ (self.Q.T @ u))  # outside the gauges and the declared list
            code, out = run(barrel(10 + seed, truth=dict(zip(self.names, delta))), "--covariance")
            self.assertEqual((code, out["status"]), (0, "converged"), out.get("reasons"))
            self.assertIn("twist", out["unconstrained_modes"])
            self.assertTrue(set(out["unconstrained_modes"]) <= set(DECLARED))
            self.assertEqual(out["undeclared_flagged"], 0)
            z.extend(whitened(out, delta))
        z = np.array(z)
        n = len(z)
        self.assertGreater(n, 500)
        self.assertLess(abs(z.mean()), 4 / math.sqrt(n))
        self.assertLess(abs(z.std() - 1), 4 / math.sqrt(2 * n))

    def test_positive_control_2_resonance_pairs_recover_twist(self):
        code, out = run(barrel(5, n_pairs=600, truth=dict(zip(self.names, self.tau * self.twist))))
        self.assertEqual((code, out["status"]), (0, "converged"), out.get("reasons"))
        tw = mode(out, "twist")
        self.assertFalse(tw["flagged"])
        self.assertNotIn("twist", out["unconstrained_modes"])
        self.assertIsNotNone(tw["amplitude_sigma"])  # control 1: unbounded (None)
        self.assertGreaterEqual(self.tau / tw["amplitude_sigma"], 5.0)
        self.assertLess(abs(tw["amplitude"] - self.tau), 2 * tw["amplitude_sigma"])
        self.assertGreater(tw["rayleigh_eigenvalue_relative"], FRAC)
        self.assertEqual(out["undeclared_flagged"], 0)
        self.assertTrue(set(out["unconstrained_modes"]) <= set(DECLARED))
        for m in out["declared_modes"]:  # flagged exactly when the mode's eigenvalue is below the threshold
            self.assertEqual(m["flagged"], m["rayleigh_eigenvalue_relative"] < FRAC,
                             (m["name"], m["rayleigh_eigenvalue_relative"]))
        # d0-shift, tilt and telescope stay exact nulls; the mass pseudo-measurement acts on the curvature, so it
        # also constrains curl (a curvature offset) besides the twist
        self.assertTrue({"d0-shift", "tilt", "telescope"} <= {m["name"] for m in out["declared_modes"] if m["flagged"]})
        self.assertIn("unconstrained-mode", out["flags"])  # d0-shift, tilt, telescope remain exact nulls
        self.assertIn("resonance-pair", out["constraints_used"]["group_kinds"])

    def test_gauges_free_is_never_converged_alone(self):
        code, out = run(barrel(2, n_tracks=800, gauges=False))
        self.assertEqual(code, 0)
        self.assertIn("unconstrained-mode", out["flags"])
        self.assertIn("undeclared", out["unconstrained_modes"])
        self.assertGreater(out["undeclared_flagged"], 0)

    def test_inject_subcommand(self):
        doc = barrel(7, n_pairs=600)
        code, out = run(doc, "--mode", "twist", "--amplitude", self.tau, "--noise-seed", 3, cmd="inject")
        self.assertEqual(code, 0, out)
        rec = out["injection"]
        self.assertFalse(rec["flagged"])
        self.assertGreaterEqual(rec["injected_over_sigma"], 5.0)
        self.assertLess(abs(rec["pull"]), 2.0)
        self.assertEqual(out["status_label"], "synthetic")
        code, out = run(barrel(7, n_tracks=800), "--mode", "twist", "--amplitude", self.tau, "--noise-seed", 3,
                        cmd="inject")
        self.assertEqual(code, 0)
        self.assertTrue(out["injection"]["flagged"])
        self.assertIsNone(out["injection"]["pull"])


@unittest.skipIf(np is None, "numpy missing")
class ChamberAndTelescope(unittest.TestCase):
    def test_muon_chambers_linked_to_inner_tracks(self):
        names = [f"S{k}C{c:02d}.u" for k in range(len(STATIONS)) for c in range(NSEC)]
        z = []
        for seed in range(3):
            truth = np.random.default_rng(50 + seed).normal(0, 300.0, len(names))
            code, out = run(chambers(20 + seed, truth=dict(zip(names, truth))), "--covariance")
            self.assertEqual((code, out["status"], out["flags"]), (0, "converged", []), out.get("reasons"))
            self.assertIn("inner-track-link", out["constraints_used"]["group_kinds"])
            z.extend(whitened(out, truth))
        z = np.array(z)
        self.assertLess(abs(z.mean()), 4 / math.sqrt(len(z)))
        self.assertLess(abs(z.std() - 1), 4 / math.sqrt(2 * len(z)))

    def test_muon_chambers_unlinked_flag_the_frame(self):
        code, out = run(chambers(30, linked=False))
        self.assertEqual(code, 0)
        self.assertIn("unconstrained-mode", out["flags"])
        self.assertEqual(out["unconstrained_modes"], ["undeclared"])
        self.assertEqual(out["spectrum"]["n_flagged"], 2 * NSEC)  # offset and slope of each sector's chambers

    def test_telescope_reference_conventions(self):
        code, out = run(telescope(1))
        self.assertEqual(code, 0)
        self.assertEqual(sorted(out["unconstrained_modes"]), ["shear", "z-scale"])
        code, out = run(telescope(1, zero_mean=("shear",)))
        self.assertEqual(out["unconstrained_modes"], ["z-scale"])
        for kw in ({"zero_mean": ("shear", "zscale")}, {"second_reference": True}):
            code, out = run(telescope(1, **kw))
            self.assertEqual((code, out["status"], out["flags"]), (0, "converged", []), kw)

    def test_tolerance_scaling_removes_units(self):
        a = run(telescope(2, zero_mean=("shear", "zscale")))[1]
        b = run(telescope(2, zero_mean=("shear", "zscale"), dz_unit_mm=True))[1]
        ea, eb = a["spectrum"]["eigenvalues_relative"], b["spectrum"]["eigenvalues_relative"]
        self.assertEqual(len(ea), len(eb))
        for x, y in zip(ea, eb):
            self.assertAlmostEqual(x, y, delta=1e-9)
        self.assertEqual(a["flags"], b["flags"])

    def test_not_converged_beyond_linear_range(self):
        doc = telescope(3, second_reference=True, truth={"P2.dx": 500.0})
        doc["linear_range"] = {"shift": 100.0, "zshift": 1000.0}
        code, out = run(doc)
        self.assertEqual((code, out["status"]), (1, "not-converged"))
        self.assertIn("P2.dx", out["fit"]["beyond_linear_range"])

    def test_not_converged_singular_local_matrix(self):
        doc = telescope(4, second_reference=True)
        doc["groups"].append({"id": "one-hit", "kind": "track", "n_local": 2, "measurements": [
            {"residual": 0.0, "sigma": SIG_X, "local": [1.0, 0.1], "global": {"P1.dx": 1.0}}]})
        code, out = run(doc)
        self.assertEqual((code, out["status"]), (1, "not-converged"))
        self.assertTrue(any("singular" in r for r in out["reasons"]))

    def test_declared_quantities_have_no_default(self):
        for key in ("tolerances", "threshold_fraction", "overlap_cut"):
            doc = telescope(5, n_tracks=50)
            del doc[key]
            code, out = run(doc)
            self.assertEqual((code, out["status"]), (2, "rejected"), key)
            self.assertIn(key, out["reasons"][0])
            self.assertIn(key, out["error"])

    def test_non_finite_inputs_rejected_as_json(self):
        doc = telescope(6, n_tracks=50, second_reference=True)
        doc["groups"][0]["measurements"][0]["sigma"] = 1e-300  # 1/sigma^2 overflows
        code, out = run(doc)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("sigma", out["error"])
        doc = telescope(6, n_tracks=50, second_reference=True)
        for row in doc["groups"][0]["measurements"]:
            row["residual"], row["global"] = 1e308, {k: 1e308 for k in row["global"]}
        code, out = run(doc)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("numerical range", out["error"])

    def test_example_subcommand_writes_a_solvable_synthetic_input(self):
        sys.path.insert(0, str(ROOT))
        from core.status import ARTIFACT_LABELS, RUN_STATUSES
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None) as tmp_dir:
            path = Path(tmp_dir) / "example.json"
            p = subprocess.run([sys.executable, "-B", str(TOOL), "example", "--out", str(path)], capture_output=True,
                               text=True, timeout=300, env=ENV)
            self.assertEqual(p.returncode, 0, p.stderr)
            w = json.loads(p.stdout)
            self.assertEqual((w["status"], w["status_label"]), ("written", "synthetic"))
            self.assertIn(w["status"], RUN_STATUSES)
            doc = json.loads(path.read_text(encoding="utf-8"))
        code, out = run(doc, status=())  # no --status: the input's own synthetic label is reported
        self.assertEqual((code, out["status"], out["flags"]), (0, "converged", []))
        self.assertEqual(out["status_label"], "synthetic")
        self.assertIn(out["status_label"], ARTIFACT_LABELS)
        self.assertEqual(out["input_description"], doc["description"])
        for name, value in doc["example_truth"].items():
            el = out["corrections"][name.split(".")[0]]["dx"]
            self.assertLess(abs(el["value"] - value), 4 * el["sigma"], name)
        self.sticky_label_cases(doc)

    def sticky_label_cases(self, doc):
        """contracts/validate.py STICKY_STATUSES: an input's sticky label survives into the report and --out."""
        bare = {k: v for k, v in doc.items()
                if k not in ("status_label", "status_labels", "not_observed")}  # no declared label
        tmp_dir = tempfile.mkdtemp(dir=os.environ.get("TMPDIR") or None)
        self.addCleanup(shutil.rmtree, tmp_dir, True)
        out_path = Path(tmp_dir) / "report.json"
        # --status unvalidated does not remove synthetic, in the report and in the file written
        code, out = run(doc, "--out", out_path, status=("--status", "unvalidated"))
        self.assertEqual((code, out["status_label"], out["status_labels"]),
                         (0, "synthetic", ["synthetic", "unvalidated"]))
        written = json.loads(out_path.read_text(encoding="utf-8"))  # the file carries every label, not one
        self.assertEqual((written["status_label"], written["status_labels"], written["not_observed"]),
                         ("synthetic", ["synthetic", "unvalidated"], True))
        self.assertEqual(run(doc, status=("--status", "preliminary"))[1]["status_label"], "synthetic")
        # a declared label with several tokens, capitalised or as a list, is split; asimov is carried like synthetic
        for declared, labels in (("Synthetic, unvalidated", ["synthetic", "unvalidated"]),
                                 (["SYNTHETIC unvalidated"], ["synthetic", "unvalidated"]),
                                 ("Asimov", ["asimov"])):
            code, out = run(dict(bare, status_label=declared), status=())
            self.assertEqual((code, out["status_labels"], out["not_observed"]), (0, labels, True), declared)
        code, out = run(dict(bare, status_label="asimov"), status=("--status", "observed"))
        self.assertEqual((code, out["status"], out["status_label"]), (2, "rejected", "asimov"))
        # an unknown token, or a label that is not a string, is rejected as JSON and nothing is written
        out_path.unlink()
        for declared in ("Synthetic toy", ["synthetic", 3], {"label": "synthetic"}):
            code, out = run(dict(bare, status_label=declared), "--out", out_path, status=())
            self.assertEqual((code, out["status"]), (2, "rejected"), declared)
            self.assertIn("error", out)
            self.assertFalse(out_path.exists())
        # "status" may hold a core run status of the run that wrote the input: ignored, except failed (a label too)
        for declared in ("ok", "written", ["converged"]):
            code, out = run(dict(bare, status=declared), status=())
            self.assertEqual((code, out["status_labels"], out["not_observed"]), (0, ["unvalidated"], False), declared)
        code, out = run(dict(bare, status="Failed"), status=())
        self.assertEqual((code, out["status_label"], out["status_labels"]), (0, "failed", ["failed"]))
        for key, declared in (("status", "bogus"), ("status_label", "ok"), ("status_labels", ["written"])):
            code, out = run(dict(bare, **{key: declared}), "--out", out_path, status=())
            self.assertEqual((code, out["status"]), (2, "rejected"), (key, declared))
            self.assertFalse(out_path.exists())
        # an upgrading --status (also abbreviated) on a synthetic input is rejected and nothing is written
        out_path.unlink(missing_ok=True)
        for flag, label in (("--status", "observed"), ("--status", "validated-in-scope"), ("--stat", "observed")):
            code, out = run(doc, "--out", out_path, status=(flag, label))
            self.assertEqual((code, out["status"], out["status_label"]), (2, "rejected", "synthetic"), (flag, label))
            self.assertIn("error", out)
            self.assertFalse(out_path.exists())
        listed = dict(bare, status=["synthetic"])  # the label under "status", as a list
        self.assertEqual(run(listed, status=())[1]["status_label"], "synthetic")
        # negative controls: a non-sticky input label is never adopted; an unlabelled input takes --status as given
        for label in (None, "observed", "validated-in-scope"):
            unlabelled = dict(bare)
            if label:
                unlabelled["status_label"] = label
            self.assertEqual(run(unlabelled, status=())[1]["status_label"], "unvalidated", label)
        code, out = run(unlabelled, status=("--status", "observed"))
        self.assertEqual((code, out["status_label"], out["status_labels"], out["not_observed"]),
                         (0, "observed", ["observed"], False))
        # inject (--noise-seed or a non-zero amplitude) is synthetic whatever --status says; upgrading is rejected
        code, out = run(unlabelled, "--mode", "shear", "--amplitude", 1e-3, "--noise-seed", 2, cmd="inject",
                        status=("--status", "unvalidated"))
        self.assertEqual((code, out["status_label"], out["not_observed"]), (0, "synthetic", True), out.get("reasons"))
        code, out = run(unlabelled, "--mode", "shear", "--amplitude", 1e-3, "--noise-seed", 2, cmd="inject",
                        status=("--status", "observed"))
        self.assertEqual((code, out["status"], out["status_label"]), (2, "rejected", "synthetic"))

    def test_python39_grammar(self):
        ast.parse(TOOL.read_text(encoding="utf-8"), feature_version=(3, 9))



EXAMPLE_ARGS = ("example", "--out")
SOLVE_ARGS = ("solve",)
LABEL_ENV = ENV
class InputLabelRule(unittest.TestCase):
    """The Stage D input-label rule (contracts/validate.py STICKY_STATUSES, UPGRADED; core.status ARTIFACT_LABELS,
    RUN_STATUSES, artifact_labels), one case per test, on the tool's own synthetic example with its labels removed.
    Every written --out file is read back; a rejection must be strict JSON with status_label, status_labels and
    error, no traceback, and no --out file."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None)
        cls.tmp = Path(cls._tmp.name)
        path = cls.tmp / "example.json"
        p = subprocess.run([sys.executable, "-B", str(TOOL), *EXAMPLE_ARGS, str(path)], capture_output=True,
                           text=True, timeout=300, env=LABEL_ENV)
        assert p.returncode == 0, p.stderr
        doc = json.loads(path.read_text(encoding="utf-8"))
        cls.bare = {k: v for k, v in doc.items()
                    if k not in ("status", "status_label", "status_labels", "not_observed")}

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def run_tool(self, labels, *status, base=None, cmd=None, extra=()):
        """Run on the bare example (or base) plus the given label keys; returns (exit code, stdout JSON, --out JSON
        or None). cmd replaces SOLVE_ARGS, extra goes after --input."""
        inp, out = self.tmp / f"{self.id()}.in.json", self.tmp / f"{self.id()}.out.json"
        if out.exists():
            out.unlink()
        inp.write_text(json.dumps(dict(self.bare if base is None else base, **labels)), encoding="utf-8")
        p = subprocess.run([sys.executable, "-B", str(TOOL), *(SOLVE_ARGS if cmd is None else cmd), "--input",
                            str(inp), *extra, "--out", str(out), *status], capture_output=True, text=True,
                           timeout=300, env=LABEL_ENV)
        self.assertNotIn("Traceback", p.stderr)
        rep = json.loads(p.stdout)
        written = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
        if p.returncode == 2:
            self.assertEqual(rep["status"], "rejected")
            for key in ("status_label", "status_labels", "error"):
                self.assertIn(key, rep)
            self.assertIsNone(written, "a rejected run writes nothing")
        else:
            self.assertIsNotNone(written)
            for key in ("status_label", "status_labels", "not_observed"):
                self.assertEqual(written[key], rep[key], key)
        return p.returncode, rep, written

    def labels_of(self, rep):
        return rep["status_label"], rep["status_labels"], rep["not_observed"]

    def test_synthetic_input_is_synthetic(self):
        code, rep, written = self.run_tool({"status_label": "synthetic"})
        self.assertNotEqual(code, 2)
        self.assertEqual(self.labels_of(written), ("synthetic", ["synthetic"], True))

    def test_synthetic_input_kept_under_status_unvalidated(self):
        code, rep, written = self.run_tool({"status_label": "synthetic"}, "--status", "unvalidated")
        self.assertEqual(self.labels_of(written), ("synthetic", ["synthetic", "unvalidated"], True))

    def test_synthetic_input_with_status_observed_rejected(self):
        code, rep, _ = self.run_tool({"status_label": "synthetic"}, "--status", "observed")
        self.assertEqual((code, rep["status_label"], rep["status_labels"]), (2, "synthetic", ["synthetic"]))

    def test_observed_labelled_input_not_adopted(self):
        for label in ("observed", "validated-in-scope", "projection"):
            code, rep, written = self.run_tool({"status_label": label})
            self.assertEqual(self.labels_of(written), ("unvalidated", ["unvalidated"], False), label)

    def test_negative_control_unlabelled_input_status_observed(self):
        code, rep, written = self.run_tool({}, "--status", "observed")
        self.assertEqual(self.labels_of(written), ("observed", ["observed"], False))

    def test_status_ok_carries_nothing(self):
        for status in ("ok", "written", "Converged", "passed"):
            code, rep, written = self.run_tool({"status": status})
            self.assertEqual(self.labels_of(written), ("unvalidated", ["unvalidated"], False), status)
        code, rep, written = self.run_tool({"status": "ok"}, "--status", "observed")
        self.assertEqual(self.labels_of(written), ("observed", ["observed"], False))

    def test_status_fail_carries_failed(self):
        for status in ("fail", "not-converged", "invalid", "rerun-required", "failed"):
            code, rep, written = self.run_tool({"status": status})
            self.assertNotEqual(code, 2, status)
            self.assertEqual(self.labels_of(written), ("failed", ["failed"], False), status)

    def test_status_fail_with_status_observed_rejected(self):
        code, rep, _ = self.run_tool({"status": "fail"}, "--status", "observed")
        self.assertEqual((code, rep["status_label"], rep["status_labels"]), (2, "failed", ["failed"]))

    def test_status_incomplete_carries_unvalidated(self):
        code, rep, written = self.run_tool({"status": "incomplete"}, "--status", "preliminary")
        self.assertEqual(self.labels_of(written), ("preliminary", ["unvalidated", "preliminary"], False))
        code, rep, _ = self.run_tool({"status": "incomplete"}, "--status", "observed")
        self.assertEqual(code, 2)

    def test_status_rejected_rejects_the_input(self):
        for status in ("rejected", "error", "refused", "missing-dependency", "not-run"):
            code, rep, _ = self.run_tool({"status": status})
            self.assertEqual(code, 2, status)
        code, rep, _ = self.run_tool({"status": "synthetic; rejected"})  # what was carried so far is reported
        self.assertEqual((code, rep["status_label"], rep["status_labels"]), (2, "synthetic", ["synthetic"]))

    def test_status_bogus_rejected(self):
        for labels in ({"status": "bogus"}, {"status": ["ok", 3]}, {"status": {"label": "ok"}}):
            code, rep, _ = self.run_tool(labels)
            self.assertEqual(code, 2, labels)

    def test_status_label_holding_a_run_status_rejected(self):
        for labels in ({"status_label": "ok"}, {"status_labels": ["written"]}, {"status_label": "incomplete"}):
            code, rep, _ = self.run_tool(labels)
            self.assertEqual(code, 2, labels)

    def test_two_label_input_written_files_carry_both(self):
        code, rep, written = self.run_tool({"status_labels": "Asimov; preliminary"})
        self.assertEqual(self.labels_of(written), ("asimov", ["asimov", "preliminary"], True))
        code, rep, written = self.run_tool({"status": "fail", "status_label": "SYNTHETIC"})
        self.assertEqual(self.labels_of(written), ("failed", ["failed", "synthetic"], True))

    def test_status_projection_accepted_and_kept(self):
        code, rep, written = self.run_tool({}, "--status", "projection")
        self.assertEqual(self.labels_of(written), ("projection", ["projection"], False))
        code, rep, written = self.run_tool({"status_label": "synthetic"}, "--status", "projection")
        self.assertEqual(self.labels_of(written), ("synthetic", ["synthetic", "projection"], True))
        code, rep, written = self.run_tool({}, "--status", "outside-validated-range")
        self.assertEqual(self.labels_of(written), ("outside-validated-range", ["outside-validated-range"], False))

    def test_example_file_carries_all_three_labels(self):
        """bin/LABEL-RULE.md item 2: the written example input carries status_label, status_labels, not_observed."""
        path = self.tmp / "example-read-back.json"
        p = subprocess.run([sys.executable, "-B", str(TOOL), *EXAMPLE_ARGS, str(path)], capture_output=True,
                           text=True, timeout=300, env=LABEL_ENV)
        self.assertEqual(p.returncode, 0, p.stderr)
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(self.labels_of(doc), ("synthetic", ["synthetic"], True))
        self.assertEqual(self.labels_of(json.loads(p.stdout)), ("synthetic", ["synthetic"], True))

    def test_json_label_keys_case_insensitive(self):
        code, rep, written = self.run_tool({"Status_Label": "synthetic"})
        self.assertEqual(self.labels_of(written), ("synthetic", ["synthetic"], True))
        code, rep, written = self.run_tool({"STATUS_LABELS": ["Asimov"]})
        self.assertEqual(self.labels_of(written), ("asimov", ["asimov"], True))
        code, rep, written = self.run_tool({"Status": "fail"})
        self.assertEqual(self.labels_of(written), ("failed", ["failed"], False))
        code, rep, _ = self.run_tool({"Status_Label": "synthetic"}, "--status", "observed")
        self.assertEqual((code, rep["status_label"]), (2, "synthetic"))
        code, rep, _ = self.run_tool({"Status_Label": "ok"})  # a run status is not a label, whatever the key case
        self.assertEqual(code, 2)

    def test_not_converged_run_carries_failed_after_status_observed(self):
        """The run's own status goes through core.status.artifact_labels: not-converged adds failed."""
        base = dict(self.bare, linear_range={"shift": 1.0})  # the example's 5-20 um shifts exceed 1 um
        code, rep, written = self.run_tool({}, "--status", "observed", base=base)
        self.assertEqual((code, rep["status"]), (1, "not-converged"))
        self.assertEqual(self.labels_of(written), ("failed", ["observed", "failed"], False))
        code, rep, written = self.run_tool({}, base=base)
        self.assertEqual(self.labels_of(written), ("failed", ["unvalidated", "failed"], False))

    def test_inject_deformation_is_synthetic_without_noise_seed(self):
        inj = ("--mode", "shear", "--amplitude", "0.01")  # at most 3.75 um, inside linear_range
        code, rep, written = self.run_tool({}, cmd=("inject",), extra=inj)
        self.assertNotEqual(code, 2, rep)
        self.assertEqual(self.labels_of(written), ("synthetic", ["synthetic"], True))
        code, rep, _ = self.run_tool({}, "--status", "observed", cmd=("inject",), extra=inj)
        self.assertEqual((code, rep["status_label"], rep["status_labels"]), (2, "synthetic", ["synthetic"]))
        # negative control: amplitude 0 and no noise seed inject nothing, so an unlabelled input keeps --status
        code, rep, written = self.run_tool({}, "--status", "observed", cmd=("inject",),
                                           extra=("--mode", "shear", "--amplitude", "0"))
        self.assertNotEqual(code, 2, rep)
        self.assertEqual(self.labels_of(written), ("observed", ["observed"], False))


if __name__ == "__main__":
    unittest.main()
