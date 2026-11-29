"""Tests of skills/hep-detector/scripts/momentum_scale_fit.py (unit T-MUSCALE; Tool hooks of
in-situ-alignment-and-momentum-scale.md).

Oracles: the test writes its own seeded generators and never imports the module under test. Expected values are the
injected truth; the model is q/pT_reco = (q/pT_true)/(1 + s) + delta (arXiv:2007.07624 sec. 6.1 eq. 22 with a scale;
arXiv:1206.4071 sec. 6.2.2 eq. 9 with delta = kappa). Tolerances were fixed before the first run: values within 2
standard deviations of the injected truth; toy pulls of mean 0 +- 3/sqrt(N) and width 1 +- 0.25 (resonance s and
delta), and width 1 +- 0.15 for the cosmics kappa (G-LBL-MINOR: 240 toys against an exact Asimov template instead of
40 against a 100k-muon one, in about the same time). Every subprocess call has a timeout. Inputs are labelled
synthetic; outputs go to a temporary folder. Run time: 160 s for the module on the login host with TMPDIR on a
shared filesystem (G-LBL-MINOR; 450 s before it, 167 s before T-MUSCALE); the charge-ratio control (100k data muons,
a 1M template) and the resonance pull test take most.

Negative controls: (1) resonance pairs with equal leg pT and an injected common sagitta, no constraint: the common
sagitta is flagged unconstrained-mode (global-sagitta), no delta is returned and the scale is not flagged; the same
input with a sagitta constraint is converged without the flag (the control discriminates). (2) cosmics with only a
multiplicative scale: kappa compatible with zero, scale not measured. (3) a charge ratio of 1.3 in data against 1.0
in the template: kappa compatible with zero with the per-sign normalisation, while a single common normalisation
(emulated here) is biased by more than 3 sigma. The samples (100k data muons against a 1M template, ten times the
data) keep the template's own fluctuations, which are not in the reported error, small, so 3 sigma keeps its meaning.
(4) cosmics with a charge sign below --n-min: low-counts naming that sign, kappa not fitted; the same data with a
lower --n-min is fitted (the control discriminates).
"""
import ast
import bisect
import json
import math
import os
import random
import stat
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "momentum_scale_fit.py"
PROPAGATE = PLUGIN / "skills" / "hep-detector" / "scripts" / "propagate_scale_distortion.py"
TIMEOUT = 120
MZ = 91.1876          # test-side reference mass (GeV); only its consistency with the generator matters
MMU = 0.1056583755    # muon mass (GeV) used by the generator
TOL = ["--scale-tolerance", "1e-4", "--sagitta-tolerance", "0.05", "--threshold-fraction", "1e-4"]
ETA4 = [-2.4, -1.2, 0.0, 1.2, 2.4]


def run(*args, timeout=TIMEOUT):
    res = subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                         timeout=timeout, cwd=str(PLUGIN))
    try:
        payload = json.loads(res.stdout)
    except ValueError:
        payload = None
    return res, payload


def leg_pt_equal(e1, e2):
    """Equal transverse momenta of two back-to-back muons of pair mass MZ (exact, muon mass included)."""
    lo, hi = 1.0, 500.0
    for _ in range(200):
        p = 0.5 * (lo + hi)
        E1 = math.sqrt(p * p * math.cosh(e1) ** 2 + MMU * MMU)
        E2 = math.sqrt(p * p * math.cosh(e2) ** 2 + MMU * MMU)
        dot = -p * p + p * p * math.sinh(e1) * math.sinh(e2)  # cos(dphi) = -1
        m2 = 2 * MMU * MMU + 2 * (E1 * E2 - dot)
        if m2 > MZ * MZ:
            hi = p
        else:
            lo = p
    return 0.5 * (lo + hi)


def region(eta, edges):
    return min(bisect.bisect_right(edges, eta) - 1, len(edges) - 2)


def make_pairs(n, seed, s=0.0, deltas=(0.0,), edges=(-2.4, 2.4), smear=0.01, eta_range=(-2.4, 2.4)):
    """Rows of synthetic pairs; deltas in 1/TeV per eta region of edges; log-normal pT smearing."""
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        e1, e2 = rng.uniform(*eta_range), rng.uniform(*eta_range)
        f1 = rng.uniform(-math.pi, math.pi)
        f2 = math.atan2(math.sin(f1 + math.pi), math.cos(f1 + math.pi))
        p = leg_pt_equal(e1, e2)
        q1 = rng.choice((1, -1))
        row = []
        for q, e, f in ((q1, e1, f1), (-q1, e2, f2)):
            d = deltas[region(e, list(edges))] / 1000.0
            inv = (q / p) / (1.0 + s) + d
            row += [q, abs(1.0 / inv) * math.exp(rng.gauss(0.0, smear)), e, f]
        rows.append(row)
    return rows


def pairs_csv(path, rows, labels=("synthetic",), extra=()):
    lines = [f"# status_label: {labels[0]}"] if labels else []
    if labels:
        lines.append("# status_labels: " + ", ".join(labels))
        lines.append("# not_observed: true")
    lines += list(extra)
    lines.append("q1,pt1,eta1,phi1,q2,pt2,eta2,phi2")
    lines += [",".join(repr(x) for x in r) for r in rows]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def cosmic_rows(n, seed, kappa=0.0, s=0.0, ratio=1.0, gamma=2.7, pt_min=200.0, sigma=0.2):
    """Synthetic cosmic muons: power-law pT above pt_min, charge ratio N+/N-, curvature smearing sigma (1/TeV)."""
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        pt = pt_min * (1.0 - rng.random()) ** (-1.0 / (gamma - 1.0))
        q = 1 if rng.random() < ratio / (1.0 + ratio) else -1
        x = (q * 1000.0 / pt) / (1.0 + s) + kappa + rng.gauss(0.0, sigma)
        if x == 0.0:
            continue
        rows.append((1 if x > 0 else -1, 1000.0 / abs(x)))
    return rows


def muons_csv(path, rows, labels=("synthetic",)):
    lines = [f"# status_labels: {', '.join(labels)}"] if labels else []
    lines.append("q,pt")
    lines += [f"{q},{pt!r}" for q, pt in rows]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


EDGES = [round(-5 + 0.25 * k, 2) for k in range(41)]


def asimov_cosmic_template(total=100000.0, sigma=0.2, c_max=5.0, gamma=2.7, x_max=6.0, h=0.002):
    """The exact (Asimov) template of cosmic_rows(kappa=0, s=0, ratio=1): weighted muons on a q/pT grid of spacing h
    (1/TeV) over [-x_max, x_max], each weight total x the probability of its grid cell. |q/pT_true| = c has
    P(c < y) = (y / c_max)^(gamma - 1) (pT = pt_min (1 - u)^(-1/(gamma - 1)), c_max = 1000 / pt_min), each charge 1/2,
    folded with the Gaussian curvature smearing (midpoint rule on the same grid, truncated at 6 sigma). The weight sum
    is total (100000, 50 times a toy), so no template fluctuation is shared by the toys."""
    n_c, n_x, off, span = round(c_max / h), round(2 * x_max / h), round(x_max / h), round(6 * sigma / h)
    a = gamma - 1.0
    kern = [math.exp(-0.5 * (d * h / sigma) ** 2) * h / (sigma * math.sqrt(2 * math.pi))
            for d in range(-span, span + 1)]
    prob = [0.0] * n_x
    for j in range(n_c):  # c in [j h, (j + 1) h], centred like the x grid: x_i = -x_max + (i + 0.5) h
        half = 0.5 * (((j + 1) * h / c_max) ** a - (j * h / c_max) ** a)
        for centre in (off + j, off - j - 1):  # q = +1 and q = -1
            for i in range(max(0, centre - span), min(n_x - 1, centre + span) + 1):
                prob[i] += half * kern[i - centre + span]
    rows = []
    for i, p in enumerate(prob):
        x = -x_max + (i + 0.5) * h
        if p > 0:
            rows.append((1 if x > 0 else -1, 1000.0 / abs(x), total * p))
    return rows


def grid(center, step=0.05, n=13):
    return [round(center + step * (k - n // 2), 4) for k in range(n)]


def param(payload, name):
    return next(p for p in payload["parameters"] if p["name"] == name)


def leftover_temporaries(target):
    """Names of the script's temporaries for target (tempfile.mkstemp prefix '.<name>.', suffix '.tmp_path')."""
    target = Path(target)
    return sorted(p.name for p in target.parent.glob(f".{target.name}.*.tmp_path"))


class _TempDirCase(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.work_dir = Path(self._temp_dir.name)

    def tearDown(self):
        self._temp_dir.cleanup()


class ResonanceControls(_TempDirCase):
    def test_negative_control_global_sagitta_is_flagged_not_returned(self):
        f = pairs_csv(self.work_dir / "neg.csv", make_pairs(5000, 11, s=1e-3, deltas=(0.5,)))
        res, out = run("resonance", f, "--reference-mass", MZ, "--mass-source", "test", *TOL, "--status",
                       "synthetic")
        self.assertEqual(res.returncode, 0, res.stdout[-800:])
        self.assertIn("unconstrained-mode", out["flags"])
        self.assertNotEqual(out["status_set"], ["converged"])
        names = [m["name"] for m in out["unconstrained_modes"]]
        self.assertEqual(names, ["global-sagitta"])
        self.assertEqual(out["unconstrained_modes"][0]["dominant_parameter"], "delta[0]")
        d = param(out, "delta[0]")
        self.assertFalse(d["measured"])
        self.assertIsNone(d["value"])
        self.assertTrue(param(out, "s")["measured"])  # a flag on the scale direction fails the control
        self.assertIn("omitted", out["propagate"]["inverse_offset"])

    def test_negative_control_discriminates_with_a_constraint(self):
        f = pairs_csv(self.work_dir / "neg.csv", make_pairs(5000, 11, s=1e-3, deltas=(0.5,)))
        res, out = run("resonance", f, "--reference-mass", MZ, "--mass-source", "test", *TOL,
                       "--sagitta-constraint", "0.5", "0.05", "synthetic cosmics", "--peak-offset", "0",
                       "synthetic truth: no lineshape")
        self.assertEqual(res.returncode, 0, res.stdout[-800:])
        self.assertEqual(out["status_set"], ["converged"])
        d = param(out, "delta[0]")
        self.assertTrue(d["measured"])
        self.assertLess(abs(d["value"] - 0.5), 2 * d["uncertainty"])

    def test_positive_control_four_regions_with_constraint(self):
        truth = (0.3, -0.2, 0.1, 0.4)
        f = pairs_csv(self.work_dir / "pos.csv", make_pairs(20000, 5, s=1e-3, deltas=truth, edges=ETA4))
        res, out = run("resonance", f, "--reference-mass", MZ, "--mass-source", "test", "--eta-edges", *ETA4,
                       *TOL, "--sagitta-constraint", repr(sum(truth) / 4), "0.05", "synthetic cosmics",
                       "--peak-offset", "0", "synthetic truth: no lineshape", "--covariance")
        self.assertEqual(res.returncode, 0, res.stdout[-800:])
        self.assertEqual(out["status_set"], ["converged"])
        self.assertNotIn("unconstrained_modes", out)
        s = param(out, "s")
        self.assertLess(abs(s["value"] - 1e-3), 2 * s["uncertainty"])
        for k, t in enumerate(truth):
            d = param(out, f"delta[{k}]")
            self.assertLess(abs(d["value"] - t), 2 * d["uncertainty"], d)
        self.assertEqual(out["constraint_used"]["source"], "synthetic cosmics")
        self.assertEqual(len(out["covariance"]["matrix"]), 5)

    def test_pulls_over_toys(self):
        truth = (0.3, -0.2, 0.1, 0.4)
        rng = random.Random(2024)
        pulls_s, pulls_d = [], []
        n = 40
        for k in range(n):
            f = pairs_csv(self.work_dir / f"toy{k}.csv", make_pairs(2000, 1000 + k, s=1e-3, deltas=truth, edges=ETA4))
            kappa = sum(truth) / 4 + rng.gauss(0.0, 0.05)
            res, out = run("resonance", f, "--reference-mass", MZ, "--mass-source", "test", "--eta-edges", *ETA4,
                           *TOL, "--sagitta-constraint", repr(kappa), "0.05", "toy", "--peak-offset", "0", "toy")
            self.assertEqual(res.returncode, 0, res.stdout[-800:])
            s, d = param(out, "s"), param(out, "delta[1]")
            pulls_s.append((s["value"] - 1e-3) / s["uncertainty"])
            pulls_d.append((d["value"] - truth[1]) / d["uncertainty"])
        for pulls in (pulls_s, pulls_d):
            mean = sum(pulls) / n
            width = math.sqrt(sum((x - mean) ** 2 for x in pulls) / (n - 1))
            self.assertLess(abs(mean), 3 / math.sqrt(n), pulls)
            self.assertLess(abs(width - 1.0), 0.25, pulls)

    def test_low_counts_region_named_and_unfitted(self):
        f = pairs_csv(self.work_dir / "low.csv", make_pairs(1000, 3, s=1e-3))
        res, out = run("resonance", f, "--reference-mass", MZ, "--mass-source", "test",
                       "--eta-edges", "-2.4", "0", "2.35", "2.4", *TOL)
        self.assertIn(res.returncode, (0, 1), res.stdout[-800:])
        self.assertIn("low-counts", out["flags"])
        self.assertEqual(out["low_count_regions"], ["eta[2.35,2.4)phi[-3.14159,3.14159)"])
        self.assertFalse(out["regions"][2]["fitted"])
        self.assertNotIn("delta[2]", [p["name"] for p in out["parameters"]])

    def test_lineshape_flag_absolute_and_relative(self):
        f = pairs_csv(self.work_dir / "d.csv", make_pairs(6000, 21, s=2e-3, deltas=(0.2, -0.2), edges=(-2.4, 0, 2.4)))
        res, out = run("resonance", f, "--reference-mass", MZ, "--mass-source", "test", "--eta-edges", "-2.4", "0",
                       "2.4", *TOL, "--sagitta-constraint", "0", "0.05", "test")
        self.assertIn("no-lineshape-correction", out["flags"])
        self.assertAlmostEqual(out["estimator_mass_gev"], out["data_estimator_mass_gev"])
        # relative: simulation with the same smearing and no bias; the difference is the injected bias
        sim = pairs_csv(self.work_dir / "sim.csv", make_pairs(6000, 22))
        res, out = run("resonance", f, "--reference-sample", sim, "--eta-edges", "-2.4", "0", "2.4", *TOL,
                       "--sagitta-constraint", "0", "0.05", "test")
        self.assertEqual(res.returncode, 0, res.stdout[-800:])
        self.assertNotIn("no-lineshape-correction", out["flags"])
        self.assertEqual(out["inputs"]["mode"], "relative")
        s = param(out, "s")
        self.assertLess(abs(s["value"] - 2e-3), 2 * s["uncertainty"])
        d0 = param(out, "delta[0]")
        self.assertLess(abs(d0["value"] - 0.2), 2 * d0["uncertainty"])

    def test_extrapolated_outside_anchor_range(self):
        f = pairs_csv(self.work_dir / "e.csv", make_pairs(2000, 9, s=1e-3))
        args = ("resonance", f, "--reference-mass", MZ, "--mass-source", "test", *TOL, "--sagitta-constraint", "0",
                "0.05", "test", "--peak-offset", "0", "test")
        res, out = run(*args, "--apply-range", "20", "40")
        lo, hi = out["anchors"]["pt_min_gev"], out["anchors"]["pt_max_gev"]
        self.assertTrue(lo < 20 and hi > 40)
        self.assertNotIn("extrapolated", out["flags"])
        res, out = run(*args, "--apply-range", "20", "1000")
        self.assertIn("extrapolated", out["flags"])
        self.assertEqual(out["apply_range_gev"], [20.0, 1000.0])

    def test_propagate_block_round_trips(self):
        f = pairs_csv(self.work_dir / "p.csv", make_pairs(3000, 4, s=1e-3, deltas=(0.2,)))
        res, out = run("resonance", f, "--reference-mass", MZ, "--mass-source", "test", *TOL,
                       "--sagitta-constraint", "0.2", "0.05", "test")
        block = out["propagate"]
        model = self.work_dir / "model.json"
        model.write_text(json.dumps({"variable": "pT", "unit": "GeV", "edges": [20, 40, 80, 160],
                                     "components": [{"name": "pos", "charge_sign": 1,
                                                     "spectrum": {"kind": "power-law", "index": 3.0, "norm": 1.0}}]}),
                         encoding="utf-8")
        for key, field, value in (("scale", "scale", param(out, "s")["value"]),
                                  ("inverse_offset", "delta", param(out, "delta[0]")["value"] / 1000.0)):
            r = subprocess.run([sys.executable, "-I", str(PROPAGATE), "response", str(model),
                                *block[key]["argv"]], capture_output=True, text=True, timeout=TIMEOUT,
                               cwd=str(PLUGIN))
            self.assertEqual(r.returncode, 0, r.stdout[-600:])
            self.assertAlmostEqual(json.loads(r.stdout)["inputs"][field], value, places=15)


def emulated_common_norm_kappa(data_muons, tmpl, kgrid):
    """Test-side emulation of the endpoint method with ONE common normalisation (the wrong choice)."""
    def hist(xs):
        h = [0.0] * (len(EDGES) - 1)
        for x in xs:
            if EDGES[0] <= x < EDGES[-1]:
                h[bisect.bisect_right(EDGES, x) - 1] += 1
        return h
    xd = [q * 1000.0 / pt for q, pt in data_muons]
    xt = [q * 1000.0 / pt for q, pt in tmpl]
    hd = hist(xd)
    chi = []
    for k in kgrid:
        hs = hist([x + k for x in xt])
        norm = sum(hd) / sum(hs)
        chi.append(sum((d - s * norm) ** 2 / (s * norm) for d, s in zip(hd, hs) if s > 0))
    i = min(range(len(kgrid)), key=lambda j: chi[j])
    lo = min(max(i - 2, 0), len(kgrid) - 5)
    xs, ys = kgrid[lo:lo + 5], chi[lo:lo + 5]
    # least-squares parabola, normal equations
    m = [[sum(x ** (4 - a - b) for x in xs) for b in range(3)] for a in range(3)]
    v = [sum(y * x ** (2 - a) for x, y in zip(xs, ys)) for a in range(3)]
    det = lambda M: (M[0][0] * (M[1][1] * M[2][2] - M[1][2] * M[2][1]) - M[0][1] * (M[1][0] * M[2][2] - M[1][2] * M[2][0])
                     + M[0][2] * (M[1][0] * M[2][1] - M[1][1] * M[2][0]))
    D = det(m)
    sol = []
    for c in range(3):
        mc = [row[:] for row in m]
        for r in range(3):
            mc[r][c] = v[r]
        sol.append(det(mc) / D)
    a, b = sol[0], sol[1]
    return -b / (2 * a), 1 / math.sqrt(a)


class CosmicsControls(_TempDirCase):
    def cosmics(self, data_muons, tmpl, kgrid, *extra):
        d = muons_csv(self.work_dir / "data.csv", data_muons)
        t = muons_csv(self.work_dir / "tmpl.csv", tmpl)
        return run("cosmics", d, "--template", t, "--edges", *EDGES, "--kappa-grid", *kgrid, *extra)

    def test_kappa_recovered(self):
        res, out = self.cosmics(cosmic_rows(20000, 1, kappa=0.3), cosmic_rows(200000, 2), grid(0.3))
        self.assertEqual(res.returncode, 0, res.stdout[-800:])
        self.assertEqual(out["status_set"], ["converged"])
        self.assertLess(abs(out["kappa_per_tev"] - 0.3), 2 * out["kappa_uncertainty_per_tev"])
        self.assertEqual(out["propagate"]["inverse_offset"]["delta_per_gev"], out["kappa_per_tev"] / 1000.0)
        self.assertEqual(out["sagitta_constraint_argv"][0], "--sagitta-constraint")

    def test_minimum_at_grid_edge(self):
        res, out = self.cosmics(cosmic_rows(20000, 1, kappa=0.3), cosmic_rows(200000, 2),
                                [0.6, 0.65, 0.7, 0.75, 0.8, 0.85])
        self.assertEqual(res.returncode, 1, res.stdout[-800:])
        self.assertEqual(out["status"], "not-converged")
        self.assertIn("minimum-at-grid-edge", out["flags"])
        self.assertIsNone(out["kappa_per_tev"])

    def test_negative_control_scale_only(self):
        res, out = self.cosmics(cosmic_rows(20000, 3, s=0.01), cosmic_rows(200000, 4), grid(0.0))
        self.assertEqual(res.returncode, 0, res.stdout[-800:])
        self.assertLess(abs(out["kappa_per_tev"]), 2 * out["kappa_uncertainty_per_tev"])
        self.assertFalse(out["scale"]["measured"])
        self.assertIsNone(out["scale"]["value"])
        self.assertIn("omitted", out["propagate"]["scale"])

    def test_negative_control_charge_ratio(self):
        data_muons, tmpl = cosmic_rows(100000, 5, ratio=1.3), cosmic_rows(1000000, 6, ratio=1.0)
        kgrid = grid(0.0, step=0.05, n=21)
        res, out = self.cosmics(data_muons, tmpl, kgrid)
        self.assertEqual(res.returncode, 0, res.stdout[-800:])
        self.assertLess(abs(out["kappa_per_tev"]), 2 * out["kappa_uncertainty_per_tev"])
        k_common, e_common = emulated_common_norm_kappa(data_muons, tmpl, kgrid)
        self.assertGreater(abs(k_common), 3 * e_common)  # the per-sign normalisation is what removes the bias

    def test_negative_control_low_count_sign_left_unfitted(self):
        rows = cosmic_rows(4000, 7, kappa=0.2)
        few = [r for r in rows if r[0] < 0] + [r for r in rows if r[0] > 0][:30]  # 30 positive muons
        res, out = self.cosmics(few, cosmic_rows(100000, 8), grid(0.2), "--n-min", "50")
        self.assertEqual(res.returncode, 1, res.stdout[-800:])
        self.assertEqual(out["status"], "not-converged")
        self.assertIn("low-counts", out["flags"])
        self.assertEqual(out["low_count_signs"], ["positive"])
        self.assertIsNone(out["kappa_per_tev"])
        self.assertIsNone(out["sagitta_constraint_argv"])
        self.assertNotIn("scan", out)
        self.assertIn("omitted", out["propagate"]["inverse_offset"])
        # the same data with --n-min below 30 are fitted: the flag, not the data, stops the fit
        res, out = self.cosmics(few, cosmic_rows(100000, 8), grid(0.2), "--n-min", "20")
        self.assertNotIn("low-counts", out["flags"])
        self.assertIn("scan", out)
        self.assertIsNotNone(out["kappa_per_tev"], out.get("reasons"))

    def test_kappa_uncertainty_coverage_over_toys(self):
        """240 toys against one exact (Asimov) template, so the pull width is known to about 1/sqrt(2 x 239) = 0.046
        and its tolerance is 0.15 (fixed before the first run; the 40-toy version against a 100k-muon template
        allowed 0.25 and caught a mis-scaled error only from about 1.35x). The kappa grid step is 0.01 per TeV, below
        the fitted uncertainty (about 0.028): with the 0.05 step of the other cosmics tests the five-point parabola
        moves kappa by about -0.3 sigma on average (240 toys, an independent replica of the chi2 scan), which the
        mean check would see. Negative control: the same pulls with the reported errors scaled by 1.3 or 1/1.3 fail
        the width tolerance."""
        tmpl = self.work_dir / "tmpl-asimov.csv"
        lines = ["# status_labels: synthetic", "q,pt,weight"]
        lines += [f"{q},{pt!r},{w!r}" for q, pt, w in asimov_cosmic_template()]
        tmpl.write_text("\n".join(lines) + "\n", encoding="utf-8")
        n = 240

        def toy(k):
            d = muons_csv(self.work_dir / f"toy{k}.csv", cosmic_rows(2000, 3000 + k, kappa=0.2))
            return run("cosmics", d, "--template", tmpl, "--edges", *EDGES, "--kappa-grid", *grid(0.2, step=0.01, n=25))

        with ThreadPoolExecutor(max_workers=4) as pool:  # four subprocesses at a time: the wait is mostly start-up
            results = list(pool.map(toy, range(n)))
        pulls = []
        for res, out in results:
            self.assertEqual(res.returncode, 0, res.stdout[-800:])
            self.assertEqual(out["warnings"], [])  # the template weight is 50 times the data's
            pulls.append((out["kappa_per_tev"] - 0.2) / out["kappa_uncertainty_per_tev"])

        def mean_width(xs):
            m = sum(xs) / n
            return m, math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))

        mean, width = mean_width(pulls)
        self.assertLess(abs(mean), 3 / math.sqrt(n), pulls)
        self.assertLess(abs(width - 1.0), 0.15, (mean, width))
        for factor in (1.3, 1 / 1.3):  # a reported error mis-scaled by this factor divides every pull by it
            _, w = mean_width([x / factor for x in pulls])
            self.assertGreater(abs(w - 1.0), 0.15, (factor, w))


class CliAndLabels(_TempDirCase):
    def pairs(self, labels=("synthetic",), extra=(), name="l.csv"):
        return pairs_csv(self.work_dir / name, make_pairs(400, 8, s=1e-3), labels=labels, extra=extra)

    def fit(self, f, *extra, out=None):
        args = ["resonance", f, "--reference-mass", MZ, "--mass-source", "test", *TOL, "--n-min", "10",
                "--sagitta-constraint", "0", "0.1", "test", *extra]
        if out:
            args += ["--out", out]
        return run(*args)

    def assert_rejected(self, res, out, written=None):
        self.assertEqual(res.returncode, 2, res.stdout[-600:] + res.stderr[-600:])
        self.assertNotIn("Traceback", res.stderr)
        self.assertEqual(out["status"], "rejected")
        self.assertIn("status_labels", out)
        if written is not None:
            self.assertFalse(Path(written).exists())
            self.assertEqual(leftover_temporaries(written), [])

    def test_leftover_check_matches_the_script_temporary_name(self):
        # negative control of the check itself: a planted file named like the script's temporary is found
        target = self.work_dir / "o.json"
        self.assertEqual(leftover_temporaries(target), [])
        (self.work_dir / ".o.json.k3x9q1.tmp_path").write_text("x", encoding="utf-8")
        self.assertEqual(leftover_temporaries(target), [".o.json.k3x9q1.tmp_path"])
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('prefix=f".{target.name}."', text)
        self.assertIn('suffix=".tmp_path"', text)

    def test_written_files_respect_the_umask(self):
        mask = os.umask(0o022)
        os.umask(mask)
        expect = 0o666 & ~mask
        o = self.work_dir / "o.json"
        res, out = self.fit(self.pairs(), out=o)
        self.assertIn(res.returncode, (0, 1), res.stdout[-600:])
        ex = self.work_dir / "ex.csv"
        res, _ = run("example", "--out", ex, "--pairs", "20")
        self.assertEqual(res.returncode, 0, res.stdout[-600:])
        for path in (o, ex):
            with self.subTest(path=path.name):
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), expect)
                self.assertEqual(leftover_temporaries(path), [])

    def test_missing_file(self):
        res, out = self.fit(self.work_dir / "nope.csv")
        self.assert_rejected(res, out)

    def test_bad_numbers_rejected(self):
        rows = make_pairs(50, 1)
        for bad, value in (("pt", -5.0), ("pt", float("nan")), ("charge", 2), ("same-sign", None)):
            with self.subTest(bad=bad):
                r = [row[:] for row in rows]
                if bad == "pt":
                    r[3][1] = value
                elif bad == "charge":
                    r[3][0] = value
                else:
                    r[3][4] = r[3][0]
                f = pairs_csv(self.work_dir / f"bad-{bad}.csv", r)
                o = self.work_dir / "o.json"
                res, out = self.fit(f, out=o)
                self.assert_rejected(res, out, written=o)

    def test_non_finite_arguments_rejected(self):
        f = self.pairs()
        for args in (["--scale-tolerance", "nan"], ["--threshold-fraction", "2"], ["--sagitta-tolerance", "-1"],
                     ["--sagitta-constraint", "inf", "0.1", "x"], ["--apply-range", "50", "10"]):
            with self.subTest(args=args):
                base = ["resonance", f, "--reference-mass", MZ, "--mass-source", "test"]
                tol = dict(zip(TOL[::2], TOL[1::2]))
                tol.update({args[0]: args[1]} if args[0] in tol else {})
                extra = [] if args[0] in tol else args
                res, out = run(*base, *[x for kv in tol.items() for x in kv], *extra)
                self.assert_rejected(res, out)

    def test_out_folder_missing_and_atomic(self):
        f = self.pairs()
        res, out = self.fit(f, out=self.work_dir / "no" / "o.json")
        self.assert_rejected(res, out)

    def test_synthetic_input_is_synthetic(self):
        o = self.work_dir / "o.json"
        res, out = self.fit(self.pairs(), out=o)
        self.assertEqual(out["status_label"], "synthetic")
        self.assertTrue(out["not_observed"])
        self.assertEqual(json.loads(o.read_text())["status_labels"], ["synthetic"])

    def test_synthetic_plus_unvalidated_keeps_synthetic(self):
        o = self.work_dir / "o.json"
        res, out = self.fit(self.pairs(), "--status", "unvalidated", out=o)
        written = json.loads(o.read_text())
        self.assertEqual(written["status_label"], "synthetic")
        self.assertEqual(written["status_labels"], ["synthetic", "unvalidated"])
        self.assertTrue(written["not_observed"])

    def test_synthetic_plus_observed_rejected(self):
        o = self.work_dir / "o.json"
        res, out = self.fit(self.pairs(), "--status", "observed", out=o)
        self.assert_rejected(res, out, written=o)
        self.assertEqual(out["status_labels"], ["synthetic"])

    def test_observed_input_label_not_adopted(self):
        o = self.work_dir / "o.json"
        res, out = self.fit(self.pairs(labels=("observed",)), out=o)
        written = json.loads(o.read_text())
        self.assertEqual(written["status_label"], "unvalidated")
        self.assertNotIn("observed", written["status_labels"])
        self.assertFalse(written["not_observed"])

    def test_unlabelled_input_plus_observed_is_observed(self):
        o = self.work_dir / "o.json"
        res, out = self.fit(self.pairs(labels=()), "--status", "observed", out=o)
        self.assertEqual(json.loads(o.read_text())["status_label"], "observed")

    def test_run_status_tokens(self):
        for token, expect in (("ok", ["unvalidated"]), ("fail", ["failed"]), ("incomplete", ["unvalidated"]),
                              ("converged", ["unvalidated"])):
            with self.subTest(token=token):
                o = self.work_dir / f"o-{token}.json"
                res, out = self.fit(self.pairs(labels=(), extra=(f"# status: {token}",)), out=o)
                self.assertEqual(json.loads(o.read_text())["status_labels"], expect)
        o = self.work_dir / "o-fail-observed.json"
        res, out = self.fit(self.pairs(labels=(), extra=("# status: fail",)), "--status", "observed", out=o)
        self.assert_rejected(res, out, written=o)
        for line in ("# status: rejected", "# status: bogus", "# status_label: ok", "# Status = missing-dependency"):
            with self.subTest(line=line):
                o = self.work_dir / "o-bad.json"
                res, out = self.fit(self.pairs(labels=(), extra=(line,)), out=o)
                self.assert_rejected(res, out, written=o)

    def test_two_labels_carried_into_written_file(self):
        o = self.work_dir / "o.json"
        res, out = self.fit(self.pairs(labels=("synthetic", "preliminary")), out=o)
        written = json.loads(o.read_text())
        self.assertEqual(set(written["status_labels"]), {"synthetic", "preliminary"})
        self.assertEqual(written["status_label"], "synthetic")

    def test_projection_kept_with_and_without_sticky_input(self):
        for labels, first in ((("synthetic",), "synthetic"), ((), "projection")):
            with self.subTest(labels=labels):
                o = self.work_dir / f"o-{first}.json"
                res, out = self.fit(self.pairs(labels=labels), "--status", "projection", out=o)
                self.assertIn(res.returncode, (0, 1))
                written = json.loads(o.read_text())
                self.assertIn("projection", written["status_labels"])
                self.assertEqual(written["status_label"], first)

    def test_asimov_header_and_label_column_and_template_labels(self):
        o = self.work_dir / "o.json"
        res, out = self.fit(self.pairs(labels=(), extra=("# ASIMOV pairs for a test",)), out=o)
        self.assertEqual(json.loads(o.read_text())["status_label"], "asimov")
        rows = make_pairs(400, 8)
        lines = ["q1,pt1,eta1,phi1,q2,pt2,eta2,phi2,status_label"] + [",".join(repr(x) for x in r) + ",preliminary"
                                                                      for r in rows]
        f = self.work_dir / "col.csv"
        f.write_text("\n".join(lines) + "\n", encoding="utf-8")
        res, out = self.fit(f)
        self.assertEqual(out["status_labels"], ["preliminary"])
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(3000, 1), labels=())
        t = muons_csv(self.work_dir / "t.csv", cosmic_rows(30000, 2), labels=("synthetic",))
        res, out = run("cosmics", d, "--template", t, "--edges", *EDGES, "--kappa-grid", *grid(0.0, 0.1, 9))
        self.assertEqual(out["status_label"], "synthetic")

    def test_example_written_and_fitted(self):
        ex = self.work_dir / "ex.csv"
        res, out = run("example", "--out", ex, "--pairs", "2000")
        self.assertEqual(res.returncode, 0)
        self.assertEqual(out["status"], "written")
        self.assertEqual(out["status_label"], "synthetic")
        res, out = run("resonance", ex, "--reference-mass", MZ, "--mass-source", "test", "--eta-edges", "-2.4", "0",
                       "2.4", *TOL)
        self.assertEqual(out["status_label"], "synthetic")
        self.assertIn("unconstrained-mode", out["flags"])  # no constraint: the common sagitta is free

    def test_python39_grammar_and_guard(self):
        text = SCRIPT.read_text(encoding="utf-8")
        ast.parse(text, feature_version=(3, 9))
        self.assertIn("hep-research interpreter guard", text)
        self.assertTrue(os.access(str(SCRIPT), os.R_OK))


if __name__ == "__main__":
    unittest.main()
