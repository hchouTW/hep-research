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
(emulated here) is biased by more than 3 sigma. The samples (100k data muons against an exact template of weight
5M; H-KAPPA2: an unweighted 1M template, ten times the data, is refused with template-step-noise) keep the template's
own fluctuations, which are not in the reported error, out, so 3 sigma keeps its meaning.
(4) cosmics with a charge sign below --n-min: low-counts naming that sign, kappa not fitted; the same data with a
lower --n-min is fitted (the control discriminates). (5) G-KAPPA (CosmicsGridStep): a template too sparse for chi2
to be smooth on the scale of the error is refused with coarse-kappa-grid on a coarse grid, a denser one converges;
the emulated pre-fix five-point parabola misses the dense-scan oracle by more than 0.15 sigma.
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
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# FUP4-TESTS: one BLAS/OpenMP thread, set before NumPy loads, also for the scripts this module starts. Otherwise OpenBLAS
# starts a spinning thread per CPU of the affinity mask in every process, and modules run in parallel oversubscribe the
# job's CPUs (gate-4 load timeouts). A caller's explicit setting is kept.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
from tests._script_worker import map_with_workers  # noqa: E402
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "momentum_scale_fit.py"
PROPAGATE = PLUGIN / "skills" / "hep-detector" / "scripts" / "propagate_scale_distortion.py"
TIMEOUT = 120
MZ = 91.1876          # test-side reference mass (GeV); only its consistency with the generator matters
MMU = 0.1056583755    # muon mass (GeV) used by the generator
TOL = ["--scale-tolerance", "1e-4", "--sagitta-tolerance", "0.05", "--threshold-fraction", "1e-4"]
ETA4 = [-2.4, -1.2, 0.0, 1.2, 2.4]


_here = threading.local()  # .worker: the process that run() uses in this thread, within over_toys()


def run(*args, timeout=TIMEOUT):
    worker = getattr(_here, "worker", None)
    res = worker.run(args, timeout) if worker else subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *map(str, args)], capture_output=True, text=True, timeout=timeout, cwd=str(PLUGIN))
    try:
        payload = json.loads(res.stdout)
    except ValueError:
        payload = None
    return res, payload


def over_toys(case, toy, n):
    """[toy(k) for k in range(n)] with run() in four processes that stay, because a toy is mostly start-up otherwise. The
    first and the last toy are repeated with a process of their own: the same exit code, stdout and stderr."""
    def in_worker(worker, k):
        _here.worker = worker
        return toy(k)

    results = map_with_workers(in_worker, range(n), SCRIPT, cwd=str(PLUGIN))
    for k in (0, n - 1):
        (kept, _), (alone, _) = results[k], toy(k)
        case.assertEqual((kept.returncode, kept.stdout, kept.stderr), (alone.returncode, alone.stdout, alone.stderr), k)
    return results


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
    """Rows (q, pT) or (q, pT, weight)."""
    lines = [f"# status_labels: {', '.join(labels)}"] if labels else []
    weighted = bool(rows) and len(rows[0]) == 3
    lines.append("q,pt,weight" if weighted else "q,pt")
    lines += [",".join(repr(x) if i else str(x) for i, x in enumerate(r)) for r in rows]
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
        kappas = [sum(truth) / 4 + rng.gauss(0.0, 0.05) for _ in range(n)]

        def toy(k):
            f = pairs_csv(self.work_dir / f"toy{k}.csv", make_pairs(2000, 1000 + k, s=1e-3, deltas=truth, edges=ETA4))
            return run("resonance", f, "--reference-mass", MZ, "--mass-source", "test", "--eta-edges", *ETA4,
                       *TOL, "--sagitta-constraint", repr(kappas[k]), "0.05", "toy", "--peak-offset", "0", "toy")

        for res, out in over_toys(self, toy, n):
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
        for x, w in xs:
            if EDGES[0] <= x < EDGES[-1]:
                h[bisect.bisect_right(EDGES, x) - 1] += w
        return h
    xd = [q * 1000.0 / pt for q, pt in data_muons]
    xt = [(r[0] * 1000.0 / r[1], r[2] if len(r) > 2 else 1.0) for r in tmpl]
    hd = hist([(x, 1.0) for x in xd])
    chi = []
    for k in kgrid:
        hs = hist([(x + k, w) for x, w in xt])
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
        # exact template, 50 times the data (H-KAPPA2: an unweighted 200k one is refused, template-step-noise)
        res, out = self.cosmics(cosmic_rows(20000, 1, kappa=0.3), asimov_cosmic_template(total=1e6), grid(0.3))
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
        res, out = self.cosmics(cosmic_rows(20000, 3, s=0.01), asimov_cosmic_template(total=1e6), grid(0.0))
        self.assertEqual(res.returncode, 0, res.stdout[-800:])
        self.assertLess(abs(out["kappa_per_tev"]), 2 * out["kappa_uncertainty_per_tev"])
        self.assertFalse(out["scale"]["measured"])
        self.assertIsNone(out["scale"]["value"])
        self.assertIn("omitted", out["propagate"]["scale"])

    def test_negative_control_charge_ratio(self):
        data_muons, tmpl = cosmic_rows(100000, 5, ratio=1.3), asimov_cosmic_template(total=5e6)  # charge ratio 1
        kgrid = grid(0.0, step=0.05, n=21)
        res, out = self.cosmics(data_muons, tmpl, kgrid)
        self.assertEqual(res.returncode, 0, res.stdout[-800:])
        self.assertLess(abs(out["kappa_per_tev"]), 2 * out["kappa_uncertainty_per_tev"])
        k_common, e_common = emulated_common_norm_kappa(data_muons, tmpl, kgrid)
        self.assertGreater(abs(k_common), 3 * e_common)  # the per-sign normalisation is what removes the bias

    def test_negative_control_low_count_sign_left_unfitted(self):
        rows = cosmic_rows(4000, 7, kappa=0.2)
        few = [r for r in rows if r[0] < 0] + [r for r in rows if r[0] > 0][:30]  # 30 positive muons
        res, out = self.cosmics(few, asimov_cosmic_template(), grid(0.2), "--n-min", "50")
        self.assertEqual(res.returncode, 1, res.stdout[-800:])
        self.assertEqual(out["status"], "not-converged")
        self.assertIn("low-counts", out["flags"])
        self.assertEqual(out["low_count_signs"], ["positive"])
        self.assertIsNone(out["kappa_per_tev"])
        self.assertIsNone(out["sagitta_constraint_argv"])
        self.assertNotIn("scan", out)
        self.assertIn("omitted", out["propagate"]["inverse_offset"])
        # the same data with --n-min below 30 are fitted: the flag, not the data, stops the fit
        res, out = self.cosmics(few, asimov_cosmic_template(), grid(0.2), "--n-min", "20")
        self.assertNotIn("low-counts", out["flags"])
        self.assertIn("scan", out)
        self.assertIsNotNone(out["kappa_per_tev"], out.get("reasons"))

    def test_kappa_uncertainty_coverage_over_toys(self):
        """240 toys against one exact (Asimov) template, so the pull width is known to about 1/sqrt(2 x 239) = 0.046
        and its tolerance is 0.15 (fixed before the first run; the 40-toy version against a 100k-muon template
        allowed 0.25 and caught a mis-scaled error only from about 1.35x). The kappa grid step is 0.01 per TeV, below
        the fitted uncertainty (about 0.028), so the declared grid is used as given (not refined): before G-KAPPA the
        0.05 step of the other cosmics tests moved kappa by about -0.3 sigma on average (240 toys, an independent
        replica of the chi2 scan); CosmicsGridStep now checks that step. Negative control: the same pulls with the reported errors scaled by 1.3 or 1/1.3 fail
        the width tolerance."""
        tmpl = self.work_dir / "tmpl-asimov.csv"
        lines = ["# status_labels: synthetic", "q,pt,weight"]
        lines += [f"{q},{pt!r},{w!r}" for q, pt, w in asimov_cosmic_template()]
        tmpl.write_text("\n".join(lines) + "\n", encoding="utf-8")
        n = 240

        def toy(k):
            d = muons_csv(self.work_dir / f"toy{k}.csv", cosmic_rows(2000, 3000 + k, kappa=0.2))
            return run("cosmics", d, "--template", tmpl, "--edges", *EDGES, "--kappa-grid", *grid(0.2, step=0.01, n=25))

        results = over_toys(self, toy, n)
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


def oracle_chi2(data_muons, tmpl_rows, kappa):
    """Test-side chi2 of the endpoint method (arXiv:1206.4071v2 sec. 6.2.2, PDF p. 39: squared differences over the
    simulated bin, the simulation normalised to the data separately for q/pT < 0 and > 0), written here without the
    module: data_muons (q, pT) and tmpl_rows (q, pT, weight)."""
    zero = EDGES.index(0.0)

    def hist(pairs):
        h = [0.0] * (len(EDGES) - 1)
        for x, w in pairs:
            if EDGES[0] <= x < EDGES[-1]:
                h[bisect.bisect_right(EDGES, x) - 1] += w
        return h
    hd = hist([(q * 1000.0 / pt, 1.0) for q, pt in data_muons])
    hs = hist([(q * 1000.0 / pt + kappa, w) for q, pt, w in tmpl_rows])
    nd = (sum(hd[:zero]), sum(hd[zero:]))
    ns = (sum(hs[:zero]), sum(hs[zero:]))
    chi = 0.0
    for b, (d, s) in enumerate(zip(hd, hs)):
        side = 0 if b < zero else 1
        s *= nd[side] / ns[side]
        if s > 0:
            chi += (d - s) ** 2 / s
    return chi


def _solve(m, v):
    """Gaussian elimination with partial pivoting (test-side)."""
    n = len(v)
    a = [row[:] + [v[i]] for i, row in enumerate(m)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(a[r][c]))
        a[c], a[piv] = a[piv], a[c]
        for r in range(c + 1, n):
            f = a[r][c] / a[c][c]
            a[r] = [x - f * y for x, y in zip(a[r], a[c])]
    out = [0.0] * n
    for r in range(n - 1, -1, -1):
        out[r] = (a[r][n] - sum(a[r][k] * out[k] for k in range(r + 1, n))) / a[r][r]
    return out


def oracle_dense_cubic(data_muons, tmpl_rows, lo, hi, n_points):
    """Dense scan, a different estimator from the tool's: the test-side chi2 at n_points equally spaced kappa in
    [lo, hi], a least-squares CUBIC polynomial through all of them (the source fits the chi2 values 'with a
    polynomial', arXiv:1206.4071v2 sec. 6.2.2, PDF p. 39), its minimum from the derivative's root, and the error as
    half the distance between the two kappa where the cubic rises by delta chi2 = 1 (the same page; PDG 2026
    Statistics sec. 40.2.3, eq. (40.30), p. 9), found by bisection. A cubic absorbs the asymmetry that biases a parabola; the
    dense scan averages the steps of a template's chi2 (each template entry that crosses a bin edge moves it)."""
    ks = [lo + (hi - lo) * i / (n_points - 1) for i in range(n_points)]
    cs = [oracle_chi2(data_muons, tmpl_rows, k) for k in ks]
    x0 = 0.5 * (lo + hi)
    u = [k - x0 for k in ks]
    m = [[sum(v ** (p + q) for v in u) for q in range(4)] for p in range(4)]
    rhs = [sum(c * v ** p for v, c in zip(u, cs)) for p in range(4)]
    c0, c1, c2, c3 = _solve(m, rhs)
    f = lambda v: c0 + c1 * v + c2 * v * v + c3 * v ** 3
    disc = c2 * c2 - 3 * c3 * c1  # f'(v) = c1 + 2 c2 v + 3 c3 v^2 = 0, minimum where f'' = 2 c2 + 6 c3 v > 0
    if abs(c3) < 1e-12 * abs(c2):
        vmin = -c1 / (2 * c2)
    else:
        roots = [(-c2 + sg * math.sqrt(disc)) / (3 * c3) for sg in (1, -1)]
        vmin = next(r for r in roots if 2 * c2 + 6 * c3 * r > 0)
    target = f(vmin) + 1.0

    def crossing(direction):
        a, b = vmin, vmin + direction * 1e-3
        while f(b) < target:
            a, b = b, b + direction * 1e-3
        for _ in range(100):
            mid = 0.5 * (a + b)
            a, b = (mid, b) if f(mid) < target else (a, mid)
        return 0.5 * (a + b)
    return x0 + vmin, 0.5 * (crossing(1) - crossing(-1)), (lo + hi) / 2


def five_point_parabola_minimum(xs, ys):
    """The pre-fix estimate emulated in the test (negative control): least-squares parabola through five points."""
    x0 = sum(xs) / len(xs)
    u = [x - x0 for x in xs]
    s = [sum(v ** k for v in u) for k in range(5)]
    t = [sum(y * v ** k for v, y in zip(u, ys)) for k in range(3)]
    m = [[s[4], s[3], s[2]], [s[3], s[2], s[1]], [s[2], s[1], s[0]]]
    det = lambda M: (M[0][0] * (M[1][1] * M[2][2] - M[1][2] * M[2][1]) - M[0][1] * (M[1][0] * M[2][2] - M[1][2] * M[2][0])
                     + M[0][2] * (M[1][0] * M[2][1] - M[1][1] * M[2][0]))
    v = [t[2], t[1], t[0]]
    sol = []
    for c in range(3):
        mc = [row[:] for row in m]
        for r in range(3):
            mc[r][c] = v[r]
        sol.append(det(mc) / det(m))
    return x0 - sol[1] / (2 * sol[0])


def noisy_weighted_rows():
    """(q, pT, weight): cosmic_rows(100000, 8) with weights uniform in [0.5, 1.5] (random.Random(9))."""
    rw = random.Random(9)
    return [(q, pt, rw.uniform(0.5, 1.5)) for q, pt in cosmic_rows(100000, 8)]


class CosmicsGridStep(_TempDirCase):
    """G-KAPPA: the kappa estimate must not depend on how coarse the declared --kappa-grid is (finding
    G-KAPPA-GRID-STEP: at step 0.05/TeV with a fitted error of about 0.028/TeV the five-point parabola moved kappa by
    -0.32 sigma on average, with status converged and no warning). Oracles, none importing the module: (1) a
    test-side chi2 scanned densely (121 points over [0.08, 0.32]/TeV, then 161 over +-2 sigma), a least-squares
    cubic through the scan, its minimum and delta chi2 = 1 half-width (oracle_dense_cubic; PDG 2026 Statistics sec.
    40.2.3: the chi2 minimum defines the least-squares estimate, eq. (40.20), p. 8, and chi2_min + 1 gives one
    standard deviation, eq. (40.30), p. 9); (2) the toy pull mean at the coarse step against the
    injected truth (an unbiased estimator; arXiv:1206.4071v2 sec. 6.2.2, PDF p. 39, reports pulls of zero mean and
    unit width for the method). Tolerances: kappa within 0.05 sigma of the oracle minimum (a parabola through nine
    points over +-0.8 sigma leaves about 0.02 sigma of the cubic-term shift; the oracle's own cubic over +-2 sigma
    agrees with the tool's unchanged fine-grid path within 0.02 sigma on eight toys); pull mean within 3/sqrt(N) of 0
    (N = 240 unit-width pulls) and width within 0.15 of 1 (as the coverage test); errors within 10%: the lattice of
    the Asimov template (spacing 0.002/TeV) leaves steps of about 0.3 in chi2 when it crosses the bin edges, which
    spread a curvature error from a few points by about 3% per toy (eight toys, G-KAPPA study). The first version of
    oracle (1) searched the minimum directly on a 0.0005/TeV grid; those steps made it wrong by up to 0.5 sigma (an
    oracle defect, found on the parent before any fix), so it was replaced by the dense cubic fit, and the error
    tolerance was set from that study, not from a failing check of the fix. The pre-fix shift is -0.32 +- 0.05 sigma
    per toy (V-G-LBL-MINOR 1), so the kappa and pull checks discriminate."""

    def asimov_template(self):
        rows = asimov_cosmic_template()
        path = self.work_dir / "tmpl-asimov.csv"
        lines = ["# status_labels: synthetic", "q,pt,weight"] + [f"{q},{pt!r},{w!r}" for q, pt, w in rows]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path, rows

    def fit(self, data_csv, tmpl, kgrid):
        return run("cosmics", data_csv, "--template", tmpl, "--edges", *EDGES, "--kappa-grid", *kgrid)

    def test_coarse_grid_against_dense_scan_oracle(self):
        tmpl, rows = self.asimov_template()
        for seed in (3000, 3001, 3002):
            data_muons = cosmic_rows(2000, seed, kappa=0.2)
            d = muons_csv(self.work_dir / f"d{seed}.csv", data_muons)
            k_wide, e_wide, _ = oracle_dense_cubic(data_muons, rows, 0.08, 0.32, 121)
            k_or, e_or, _ = oracle_dense_cubic(data_muons, rows, k_wide - 2 * e_wide, k_wide + 2 * e_wide, 161)
            res, out = self.fit(d, tmpl, grid(0.2))  # step 0.05/TeV, about 1.8 sigma
            self.assertEqual(res.returncode, 0, res.stdout[-800:])
            self.assertEqual(out["status"], "converged")
            self.assertLess(abs(out["kappa_per_tev"] - k_or), 0.05 * e_or, (seed, out["kappa_per_tev"], k_or, e_or))
            self.assertLess(abs(out["kappa_uncertainty_per_tev"] / e_or - 1.0), 0.10,
                            (seed, out["kappa_uncertainty_per_tev"], e_or))
            # negative control (the pre-fix estimate, emulated): the five-point parabola on the declared grid
            g = grid(0.2)
            cs = [oracle_chi2(data_muons, rows, k) for k in g]
            i = min(range(len(g)), key=lambda j: cs[j])
            lo = min(max(i - 2, 0), len(g) - 5)
            k_old = five_point_parabola_minimum(g[lo:lo + 5], cs[lo:lo + 5])
            self.assertGreater(abs(k_old - k_or), 0.15 * e_or, (seed, k_old, k_or))

    def test_pull_mean_at_coarse_step_over_toys(self):
        tmpl, _ = self.asimov_template()
        n = 240

        def toy(k):
            d = muons_csv(self.work_dir / f"toy{k}.csv", cosmic_rows(2000, 3000 + k, kappa=0.2))
            return self.fit(d, tmpl, grid(0.2))  # step 0.05/TeV

        results = over_toys(self, toy, n)
        pulls = []
        for res, out in results:
            self.assertEqual(res.returncode, 0, res.stdout[-800:])
            pulls.append((out["kappa_per_tev"] - 0.2) / out["kappa_uncertainty_per_tev"])
        mean = sum(pulls) / n
        width = math.sqrt(sum((x - mean) ** 2 for x in pulls) / (n - 1))
        self.assertLess(abs(mean), 3 / math.sqrt(n), (mean, width))
        self.assertLess(abs(width - 1.0), 0.15, (mean, width))

    def test_property_result_does_not_depend_on_the_declared_step(self):
        tmpl, _ = self.asimov_template()
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3005, kappa=0.2))
        fits = []
        for kgrid in (grid(0.2), grid(0.2, step=0.04, n=15), grid(0.23, step=0.07, n=9), grid(0.2, step=0.01, n=25)):
            res, out = self.fit(d, tmpl, kgrid)
            self.assertEqual(res.returncode, 0, res.stdout[-800:])
            fits.append((out["kappa_per_tev"], out["kappa_uncertainty_per_tev"]))
        k0, e0 = fits[-1]
        for k, e in fits[:-1]:
            self.assertLess(abs(k - k0), 0.05 * e0, fits)
            self.assertLess(abs(e / e0 - 1.0), 0.10, fits)

    def test_refinement_block_and_warning_on_a_coarse_grid(self):
        tmpl, _ = self.asimov_template()
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3000, kappa=0.2))
        res, out = self.fit(d, tmpl, grid(0.2))
        self.assertEqual(res.returncode, 0, res.stdout[-800:])
        ref = out["refinement"]
        self.assertTrue(ref["refined"])
        self.assertAlmostEqual(ref["declared_step_per_tev"], 0.05, places=12)
        self.assertGreater(ref["declared_step_per_tev"],
                           ref["step_fraction_max"] * ref["declared_fit"]["kappa_uncertainty_per_tev"])
        last = ref["iterations"][-1]
        self.assertEqual(out["parabola"], last["parabola"])
        self.assertEqual(out["kappa_per_tev"], last["kappa_per_tev"])
        self.assertLessEqual(last["step_per_tev"], ref["step_fraction_max"] * out["kappa_uncertainty_per_tev"])
        self.assertTrue(any("refinement block" in w for w in out["warnings"]), out["warnings"])
        self.assertEqual(out["sagitta_constraint_argv"][1], repr(out["kappa_per_tev"]))
        # a fine grid is not refined and carries no warning
        res, out = self.fit(d, tmpl, grid(0.2, step=0.01, n=25))
        self.assertFalse(out["refinement"]["refined"])
        self.assertNotIn("iterations", out["refinement"])
        self.assertEqual(out["warnings"], [])

    def test_refused_when_the_chi2_is_not_smooth_on_the_error_scale(self):
        """A template on a lattice of 0.05/TeV (exact weights, but entries only every 0.05/TeV) makes chi2 a step
        function on the scale of the error (0.028/TeV): the refined points see no minimum, so the fit is refused with
        coarse-kappa-grid instead of returning the declared grid's parabola. Control: the same data with the lattice
        at 0.025/TeV are refined and converged (the template, not the grid, stops the fit)."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3000, kappa=0.2))
        for h, refused in ((0.05, True), (0.025, False)):
            path = self.work_dir / f"tmpl{h}.csv"
            lines = ["# status_labels: synthetic", "q,pt,weight"]
            lines += [f"{q},{pt!r},{w!r}" for q, pt, w in asimov_cosmic_template(h=h)]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            res, out = self.fit(d, path, grid(0.2))
            if refused:
                self.assertEqual(res.returncode, 1, res.stdout[-800:])
                self.assertEqual(out["status_set"], ["not-converged", "coarse-kappa-grid"])
                self.assertIsNone(out["kappa_per_tev"])
                self.assertIsNone(out["sagitta_constraint_argv"])
                self.assertIn("omitted", out["propagate"]["inverse_offset"])
                self.assertIn("refinement around the minimum failed", out["error"])
                self.assertTrue(out["refinement"]["refined"])
            else:
                self.assertEqual(res.returncode, 0, res.stdout[-800:])
                self.assertEqual(out["status_set"], ["converged"])
                self.assertTrue(out["refinement"]["refined"])

    def test_very_coarse_grids_refused_or_within_3_sigma(self):
        """V-G-KAPPA-1: on grids of step 0.5 to 1/TeV (18 to 36 fitted errors) the session-1 refinement accepted a
        flat chi2 window (range 0, a rounding-noise curvature) as converged, e.g. seed 3000 on -0.8 ... 1.2 gave
        -0.149 +- 509.8/TeV and seed 3003 on -1.8 ... 2.2 gave -0.590 +- 76.5/TeV. Rule (from the rework brief,
        fixed before the run): every result is refused (coarse-kappa-grid, no kappa) or lies within 3 reported
        standard deviations of the same data's fine-grid (0.01/TeV, not refined) value, with an error at most 10
        times the fine-grid error."""
        tmpl, _ = self.asimov_template()
        cases = [(3000, [-0.8, -0.3, 0.2, 0.7, 1.2]), (3003, [-1.8, -0.8, 0.2, 1.2, 2.2])]
        for seed in range(3000, 3006):
            cases += [(seed, grid(0.2, step=0.5, n=5)), (seed, grid(0.0, step=1.0, n=7))]
        fine = {}

        def one(case):   # reads the file the fine-grid loop wrote: cases of one seed run in parallel threads
            seed, kgrid = case
            return case, self.fit(self.work_dir / f"d{seed}.csv", tmpl, kgrid)

        for seed in range(3000, 3006):
            d = muons_csv(self.work_dir / f"d{seed}.csv", cosmic_rows(2000, seed, kappa=0.2))
            res, out = self.fit(d, tmpl, grid(0.2, step=0.01, n=25))
            self.assertEqual(out["status_set"], ["converged"], res.stdout[-800:])
            fine[seed] = (out["kappa_per_tev"], out["kappa_uncertainty_per_tev"])
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(one, cases))
        for (seed, kgrid), (res, out) in results:
            k_fine, e_fine = fine[seed]
            if out["kappa_per_tev"] is None:
                self.assertEqual(res.returncode, 1, res.stdout[-800:])
                self.assertIn("coarse-kappa-grid", out["flags"], (seed, kgrid, out.get("reasons")))
                continue
            self.assertEqual(res.returncode, 0, res.stdout[-800:])
            k, e = out["kappa_per_tev"], out["kappa_uncertainty_per_tev"]
            self.assertLessEqual(e, 10 * e_fine, (seed, kgrid, k, e, e_fine))
            self.assertLessEqual(abs(k - k_fine), 3 * e, (seed, kgrid, k, e, k_fine))

    def test_refusal_remedy_names_the_template_first(self):
        """V-G-KAPPA-2: when chi2 is not smooth on the scale of a refined error (finite template entries), the
        remedy leads with the template, then the grid step."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3000, kappa=0.2))
        path = self.work_dir / "tmpl-lattice.csv"
        lines = ["# status_labels: synthetic", "q,pt,weight"]
        lines += [f"{q},{pt!r},{w!r}" for q, pt, w in asimov_cosmic_template(h=0.05)]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        res, out = self.fit(d, path, grid(0.2))
        self.assertEqual(res.returncode, 1, res.stdout[-800:])
        reason = next(r for r in out["reasons"] if "refinement around the minimum failed" in r)
        self.assertIn("; first use a template with more", reason)
        self.assertLess(reason.index("template with more"), reason.index("a grid with a step"), reason)

    def test_refusal_remedy_order_per_refusal_kind(self):
        """G-KAPPA-CAP-REMEDY (V2-G-KAPPA-2): the remedy follows the cause of the refusal. A flat or minimum-less
        window after the first round (template entries too sparse for the error) leads with the template; the round
        cap ('no stable minimum after 4 refinements', on a smooth exact template) and a flat first window (set by the
        declared grid's own error) lead with the grid step, the template second. Cases found on the unit fixtures
        before the change: seed 3002 at step 0.15/TeV, 9 points, reaches the cap; seed 3000 on -0.8 ... 1.2 is flat in
        its first round. Control: the same data on a 0.01/TeV grid converge (the grid, not the template, stops them)."""
        tmpl, _ = self.asimov_template()
        lattice = self.work_dir / "tmpl-lattice.csv"
        lines = ["# status_labels: synthetic", "q,pt,weight"]
        lines += [f"{q},{pt!r},{w!r}" for q, pt, w in asimov_cosmic_template(h=0.05)]
        lattice.write_text("\n".join(lines) + "\n", encoding="utf-8")
        d = {s: muons_csv(self.work_dir / f"d{s}.csv", cosmic_rows(2000, s, kappa=0.2)) for s in (3000, 3002)}
        cases = [("template-first", d[3000], lattice, grid(0.2), None),
                 ("grid-first", d[3002], tmpl, grid(0.2, step=0.15, n=9), "no stable minimum after 4 refinements"),
                 ("grid-first", d[3000], tmpl, [-0.8, -0.3, 0.2, 0.7, 1.2], "chi2 is flat over the refined points")]
        for order, data_csv, template, kgrid, kind in cases:
            res, out = self.fit(data_csv, template, kgrid)
            self.assertEqual(res.returncode, 1, res.stdout[-800:])
            self.assertIn("coarse-kappa-grid", out["flags"])
            reason = next(r for r in out["reasons"] if "refinement around the minimum failed" in r)
            if kind:
                self.assertIn(kind, reason)
            first_template, first_grid = reason.index("template with more"), reason.index("a grid with a step")
            if order == "template-first":
                self.assertLess(first_template, first_grid, reason)
            else:
                self.assertLess(first_grid, first_template, reason)
        for s in (3000, 3002):
            res, out = self.fit(d[s], tmpl, grid(0.2, step=0.01, n=25))
            self.assertEqual(out["status_set"], ["converged"], res.stdout[-800:])

    def noisy_weighted_template(self):
        """A simulated-like template of 100000 muons (50 times a toy) with random weights in [0.5, 1.5]: chi2 is
        rough on the scale of single entries, as with any finite sample; since H-KAPPA-WR the tool predicts that step
        noise from the sum of squared weights (a converged fit on it is refused with template-step-noise)."""
        rows = noisy_weighted_rows()
        path = self.work_dir / "tmpl-noisy-weighted.csv"
        lines = ["# status_labels: synthetic", "q,pt,weight"] + [f"{q},{pt!r},{w!r}" for q, pt, w in rows]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def test_false_minimum_on_a_very_coarse_grid_refused(self):
        """G-KAPPA-FALSE-MINIMUM (V2-G-KAPPA-1): on a 1/TeV grid of nine points the five-point parabola's
        minimum lands where chi2 is thousands and locally rough; successive small windows there were accepted as
        converged, e.g. seed 3011 on grid(0.6, step=1.0, n=9) gave 0.8527 +- 0.0002/TeV (truth 0.2) at the
        parent. Rule (fixed before the run): each case is refused with coarse-kappa-grid, naming the declared
        grid point whose chi2 is lower than the refined minimum's, and kappa is not returned. Oracle (general
        result, test-side chi2, on a converged result only): the chi2 at a least-squares minimum is not above
        the chi2 at any scanned point (PDG 2026 Statistics sec. 40.2.3, eq. (40.20)); 1 is allowed for the
        template's steps. Negative control (the pre-fix start, emulated): the declared grid's five-point parabola lies
        more than 0.5/TeV from the truth in each case. Cases found on this template before the fix (seeds 3011, 3025,
        3039; the grid offsets as found). Control: the same data on a 0.01/TeV grid converge within 0.15/TeV of
        the truth (the grid, not the data, makes the false minimum); since H-KAPPA-WR that fine-grid fit is refused with
        template-step-noise (weighted random entries are checked), and its parabola is the one compared."""
        tmpl = self.noisy_weighted_template()
        cases = [(3011, 0.4), (3025, -0.25), (3039, -0.25)]
        d = {s: muons_csv(self.work_dir / f"d{s}.csv", cosmic_rows(2000, s, kappa=0.2)) for s, _ in cases}

        def one(case):
            s, off = case
            return case, self.fit(d[s], tmpl, grid(0.2 + off, step=1.0, n=9))

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(one, cases))
        rows = [(q, pt, w) for q, pt, w in noisy_weighted_rows()]
        for (s, off), (res, out) in results:
            if out["kappa_per_tev"] is not None:   # oracle: a chi2 minimum lies below every scanned chi2 (+1)
                data_muons = cosmic_rows(2000, s, kappa=0.2)
                kgrid = grid(0.2 + off, step=1.0, n=9)
                floor = min(oracle_chi2(data_muons, rows, k) for k in kgrid)
                at_kappa = oracle_chi2(data_muons, rows, out["kappa_per_tev"])
                self.assertLessEqual(at_kappa, floor + 1.0, (s, off, out["kappa_per_tev"], at_kappa, floor))
            self.assertEqual(res.returncode, 1, (s, off, out.get("kappa_per_tev"),
                                                 out.get("kappa_uncertainty_per_tev")))
            self.assertIn("coarse-kappa-grid", out["flags"])
            self.assertIsNone(out["kappa_per_tev"])
            reason = next(r for r in out["reasons"] if "refinement around the minimum failed" in r)
            self.assertIn("is worse than the declared grid point", reason)
            self.assertLess(reason.index("a grid with a step"), reason.index("template with more"), reason)
        for s, off in cases:   # negative control: the pre-fix declared five-point parabola, emulated, lands far away
            data_muons = cosmic_rows(2000, s, kappa=0.2)
            kgrid = grid(0.2 + off, step=1.0, n=9)
            cs = [oracle_chi2(data_muons, rows, k) for k in kgrid]
            i = min(range(len(kgrid)), key=lambda j: cs[j])
            lo = min(max(i - 2, 0), len(kgrid) - 5)
            self.assertGreater(abs(five_point_parabola_minimum(kgrid[lo:lo + 5], cs[lo:lo + 5]) - 0.2), 0.5, (s, off))
        res, out = self.fit(d[3011], tmpl, grid(0.2, step=0.01, n=25))
        # H-KAPPA-WR: this 100k weighted template is now refused on the fine grid for its step noise (not for the
        # grid); its parabola still lies near the truth
        self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"], res.stdout[-800:])
        p = out["parabola"]
        self.assertLess(abs(-p["b"] / (2 * p["a"]) - 0.2), 0.15)

    def test_refined_error_too_small_for_the_declared_scan_refused(self):
        """G-KAPPA-FALSE-MINIMUM, second form (H-KAPPA2 study, V2-G-KAPPA-1 step 0.5 toys): near the right minimum, a
        refined window set by a far too small declared-grid error can take its curvature from the chi2 steps of a
        finite template, e.g. seed 3000 on grid(0.4, step=0.5, n=9) gave 0.2210 +- 0.0036/TeV at the parent (the
        exact-template error is 0.028). The refined parabola then predicts at both declared points next to its
        minimum a chi2 rise many times the scanned one. Oracle (independent implementation, on a converged result
        only): the dense scan of the test-side chi2 (oracle_dense_cubic, 41 then 41 points); a converged kappa must
        lie within 3 reported errors of its minimum, with an error at least half of its delta chi2 = 1 half-width.
        Rule (fixed before the run): each case is refused with
        coarse-kappa-grid naming that check, with the template first in the remedy, and the refinement block keeps
        the scan_check ratios (all above 4). Control: on the exact template the ratios of accepted refinements stay
        below 1.1 at steps 0.05 to 0.5/TeV (160 toys, H-KAPPA2 study), here seed 3000 at step 0.2."""
        tmpl = self.noisy_weighted_template()
        cases = [3000, 3039, 3044]
        d = {s: muons_csv(self.work_dir / f"d{s}.csv", cosmic_rows(2000, s, kappa=0.2)) for s in cases}

        def one(s):
            return s, self.fit(d[s], tmpl, grid(0.2 + 0.4 * 0.5, step=0.5, n=9))

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(one, cases))
        rows = noisy_weighted_rows()
        for s, (res, out) in results:
            if out["kappa_per_tev"] is not None:   # oracle: dense scan of the test-side chi2 (41 + 41 points)
                data_muons = cosmic_rows(2000, s, kappa=0.2)
                k_w, e_w, _ = oracle_dense_cubic(data_muons, rows, 0.05, 0.35, 41)
                k_or, e_or, _ = oracle_dense_cubic(data_muons, rows, k_w - 2 * e_w, k_w + 2 * e_w, 41)
                k, e = out["kappa_per_tev"], out["kappa_uncertainty_per_tev"]
                self.assertGreaterEqual(e, 0.5 * e_or, (s, k, e, k_or, e_or))
                self.assertLessEqual(abs(k - k_or), 3 * e, (s, k, e, k_or, e_or))
            self.assertEqual(res.returncode, 1, (s, out.get("kappa_per_tev"), out.get("kappa_uncertainty_per_tev")))
            self.assertIn("coarse-kappa-grid", out["flags"])
            reason = next(r for r in out["reasons"] if "refinement around the minimum failed" in r)
            self.assertIn("is too small for the declared scan", reason)
            self.assertLess(reason.index("template with more"), reason.index("a grid with a step"), reason)
            ratios = [x["ratio"] for x in out["refinement"]["scan_check"]["bracket"]]
            self.assertEqual(len(ratios), 2)
            self.assertGreater(min(ratios), 4.0)
        exact, _ = self.asimov_template()
        res, out = self.fit(d[3000], exact, grid(0.2, step=0.2, n=9))
        self.assertEqual(out["status_set"], ["converged"], res.stdout[-800:])
        self.assertLess(max(x["ratio"] for x in out["refinement"]["scan_check"]["bracket"]), 1.1)

    def test_regression_fine_grid_numbers_do_not_move(self):
        """Pinned values from the parent commit 41d22685b (a regression record, not an oracle): grids whose step is
        already at most half the fitted error give the same numbers to 1e-12 relative. H-KAPPA2: the second case (an
        unweighted template of 10 times the data) is now refused with template-step-noise; its parabola, still
        reported, keeps the pinned numbers."""
        tmpl, _ = self.asimov_template()
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3000, kappa=0.2))
        res, out = self.fit(d, tmpl, grid(0.2, step=0.01, n=25))
        pins = [(out, 0.2055017081187185, 0.02857693995770442, (1224.5275353378418, -503.28500030066186,
                                                                  94.11241061244769), [0.19, 0.2, 0.21, 0.22, 0.23])]
        self.assertEqual(out["warnings"], [])
        d2 = muons_csv(self.work_dir / "d2.csv", cosmic_rows(20000, 1, kappa=0.3))
        t2 = muons_csv(self.work_dir / "t2.csv", cosmic_rows(200000, 2))
        res2, out2 = self.fit(d2, t2, grid(0.3, step=0.002, n=21))
        pins.append((out2, 0.295056720344489, 0.005957275133929441, (28177.644364113465, -16628.006666217385,
                                                                      2502.003005572208), [0.294, 0.296, 0.298, 0.3, 0.302]))
        self.assertEqual(res.returncode, 0, res.stdout[-800:])
        self.assertEqual(res2.returncode, 1, res2.stdout[-800:])
        self.assertEqual(out2["status_set"], ["not-converged", "template-step-noise"])
        for o, k, e, abc, pts in pins:
            p = o["parabola"]
            self.assertAlmostEqual(-p["b"] / (2 * p["a"]) / k, 1.0, delta=1e-12)
            self.assertAlmostEqual(p["a"] ** -0.5 / e, 1.0, delta=1e-12)
        self.assertEqual(out["status_set"], ["converged"])
        self.assertAlmostEqual(out["kappa_per_tev"] / pins[0][1], 1.0, delta=1e-12)
        self.assertAlmostEqual(out["kappa_uncertainty_per_tev"] / pins[0][2], 1.0, delta=1e-12)
        for o, k, e, abc, pts in pins:
            for key, v in zip("abc", abc):
                self.assertAlmostEqual(o["parabola"][key] / v, 1.0, delta=1e-12)
            self.assertEqual(o["parabola"]["points"], pts)


class CosmicsTemplateSteps(_TempDirCase):
    """G-KAPPA-TEMPLATE-WEIGHT (V-G-KAPPA-5): an unweighted template's single entries cross the bin edges one by one
    as kappa moves, so chi2 is a step function of kappa; on the scale of the fit points the steps make the reported
    error wrong by tens of per cent and scatter kappa (20000 data muons against a 200k template: error 0.002 to
    0.005/TeV against 0.0086 with an exact template). Oracles, none importing the module: (1) the test-side chi2
    (oracle_chi2) scanned in 0.001/TeV steps: the variance of its increments about a parabola per 1/TeV is the step
    noise D the tool must report, within a factor 1.6 (independent implementation of the quantity; the H-KAPPA2 study
    found the model within about 20% for 10, 50 and 250 times the data); (2) toys with a fresh unweighted template of
    10 times the data each: pulls (kappa - truth)/error from the reported parabola have a width far above 1 (general
    result: a correct error gives width 1), and the tool must refuse at least 90% of them. Control: the same data
    with the exact template converge (H-KAPPA-SL: a lattice is checked with cell variances from second differences,
    and the exact template passes with a tiny predicted scatter; one common weight is still single entries and is
    checked; H-KAPPA-WR: unequal weights at random positions are checked with the sum of squared weights)."""

    def fit(self, data_csv, tmpl, kgrid):
        return run("cosmics", data_csv, "--template", tmpl, "--edges", *EDGES, "--kappa-grid", *kgrid)

    def assert_lattice_passes(self, out, msg=None):
        """H-KAPPA-SL (always-check rule): an exact lattice is checked like any lattice and passes: block weights
        'lattice', predicted kappa scatter and error scatter far inside the limits (below a tenth of them)."""
        self.assertEqual(out["status_set"], ["converged"], msg)
        self.assertIn("template_step_noise", out, msg)
        noise = out["template_step_noise"]
        self.assertEqual(noise["weights"], "lattice", msg)
        self.assertLess(noise["kappa_sd_per_tev"], 0.03 * out["kappa_uncertainty_per_tev"], (msg, noise))
        self.assertLess(noise["error_sd_fraction"], 0.01, (msg, noise))

    def test_unweighted_template_refused_with_its_step_noise(self):
        data_muons = cosmic_rows(2000, 3000, kappa=0.2)
        tmpl_rows = cosmic_rows(100000, 8)
        d = muons_csv(self.work_dir / "d.csv", data_muons)
        t = muons_csv(self.work_dir / "t.csv", tmpl_rows)
        res, out = self.fit(d, t, grid(0.2, step=0.01, n=25))
        self.assertEqual(res.returncode, 1, res.stdout[-800:])
        self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"])
        self.assertIsNone(out["kappa_per_tev"])
        self.assertIsNone(out["sagitta_constraint_argv"])
        self.assertIn("omitted", out["propagate"]["inverse_offset"])
        noise = out["template_step_noise"]
        p = out["parabola"]
        err = p["a"] ** -0.5
        self.assertTrue(noise["kappa_sd_per_tev"] > 0.3 * err or noise["error_sd_fraction"] > 0.1, noise)
        # oracle (1): increments of the test-side chi2 over 0.001/TeV steps around the fitted minimum
        k0 = -p["b"] / (2 * p["a"])
        ks = [k0 + 0.001 * j for j in range(-30, 31)]
        cs = [oracle_chi2(data_muons, [(q, pt, 1.0) for q, pt in tmpl_rows], k) for k in ks]
        x0 = sum(ks) / len(ks)
        u = [k - x0 for k in ks]
        m = [[sum(v ** (i + j) for v in u) for j in range(3)] for i in range(3)]
        coef = _solve(m, [sum(c * v ** i for v, c in zip(u, cs)) for i in range(3)])
        resid = [c - (coef[0] + coef[1] * v + coef[2] * v * v) for v, c in zip(u, cs)]
        inc = [b - a for a, b in zip(resid, resid[1:])]
        mean = sum(inc) / len(inc)
        d_emp = sum((x - mean) ** 2 for x in inc) / (len(inc) - 1) / 0.001
        self.assertLess(abs(math.log(noise["d_per_tev"] / d_emp)), math.log(1.6), (noise["d_per_tev"], d_emp))
        # control: the exact template (a lattice) passes the check and converges
        exact = self.work_dir / "exact.csv"
        exact.write_text("\n".join(["# status_labels: synthetic", "q,pt,weight"]
                                   + [f"{q},{pt!r},{w!r}" for q, pt, w in asimov_cosmic_template()]) + "\n",
                         encoding="utf-8")
        res, out = self.fit(d, exact, grid(0.2, step=0.01, n=25))
        self.assertEqual(out["status_set"], ["converged"], res.stdout[-800:])
        self.assert_lattice_passes(out)

    def test_constant_weight_template_refused_like_unweighted(self):
        """V-H-KAPPA2-1: a template of single entries that carries one common weight (a normalisation, here 0.5 and
        2.0) is the same template: chi2 is unchanged by the common factor, so the step noise and the refusal must be
        those of the unit-weight case (same template_step_noise numbers within 1e-9 relative, common_weight
        reported). At the parent the weight 0.5 template converged, 0.2093 +- 0.0300/TeV, with no block."""
        data_muons = cosmic_rows(2000, 3000, kappa=0.2)
        tmpl_rows = cosmic_rows(100000, 8)
        d = muons_csv(self.work_dir / "d.csv", data_muons)
        kgrid = grid(0.2, step=0.01, n=25)
        _, ref = self.fit(d, muons_csv(self.work_dir / "t1.csv", tmpl_rows), kgrid)
        self.assertEqual(ref["status_set"], ["not-converged", "template-step-noise"])
        for w in (0.5, 2.0):
            t = muons_csv(self.work_dir / f"t{w}.csv", [(q, pt, w) for q, pt in tmpl_rows])
            res, out = self.fit(d, t, kgrid)
            self.assertEqual(res.returncode, 1, (w, res.stdout[-800:]))
            self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"])
            self.assertIsNone(out["kappa_per_tev"])
            self.assertEqual(out["template_step_noise"]["common_weight"], w)
            for key in ("d_per_tev", "kappa_sd_per_tev", "error_sd_fraction"):
                self.assertAlmostEqual(out["template_step_noise"][key] / ref["template_step_noise"][key], 1.0,
                                       delta=1e-9, msg=(w, key))

    def test_unweighted_template_pulls_over_toys(self):
        n = 40

        def toy(k):
            d = muons_csv(self.work_dir / f"d{k}.csv", cosmic_rows(2000, 3000 + k, kappa=0.2))
            t = muons_csv(self.work_dir / f"t{k}.csv", cosmic_rows(20000, 5000 + k))
            return self.fit(d, t, grid(0.2, step=0.01, n=25))

        results = over_toys(self, toy, n)
        pulls, refused = [], 0
        for res, out in results:
            p = out["parabola"]
            self.assertGreater(p["a"], 0, res.stdout[-800:])
            pulls.append((-p["b"] / (2 * p["a"]) - 0.2) * math.sqrt(p["a"]))
            refused += out["kappa_per_tev"] is None   # template-step-noise, or a refused refinement
        mean = sum(pulls) / n
        width = math.sqrt(sum((x - mean) ** 2 for x in pulls) / (n - 1))
        self.assertGreaterEqual(refused, 0.9 * n, (refused, width))
        self.assertGreater(width, 1.5, width)   # negative control: these errors are no measurement

    def weighted_csv(self, name, rows):
        path = self.work_dir / name
        path.write_text("\n".join(["# status_labels: synthetic", "q,pt,weight"]
                                  + [f"{q},{pt!r},{w!r}" for q, pt, w in rows]) + "\n", encoding="utf-8")
        return path

    def test_weighted_random_template_refused_with_its_step_noise(self):
        """H-KAPPA-WR (V-H-KAPPA2-2): a weighted simulated template, entries at random positions with unequal
        weights, has the step noise of single entries, each step scaled by its entry's weight. Weights 0.2 x Exp(1)
        (mean 0.2, E[w^2] = 2 E[w]^2, so the sum of squared weights, the sum of weights and the entry count give
        D values a factor 2.5 and 2 apart). Oracle (1) as for the unweighted template, independent of the module:
        the test-side chi2 (oracle_chi2) at 121 kappa values 0.001/TeV apart around the reported parabola's
        minimum, a least-squares parabola removed, the variance of the residual's increments per 1/TeV against the
        reported d_per_tev within a factor 1.6 (compound Poisson: independent jumps add their variances, PDG 2026
        Probability sec. 39.2). Also: effective_entries is (sum w)^2 / sum w^2 of the template (1e-9 relative).
        The verifier's template (100k entries, weights uniform in [0.5, 1.5]) is refused too. Control: the exact
        template (unequal weights on a lattice) is not checked and converges, as before."""
        data_muons = cosmic_rows(2000, 3000, kappa=0.2)
        rw = random.Random(11)
        rows = [(q, pt, rw.expovariate(5.0)) for q, pt in cosmic_rows(100000, 8)]
        d = muons_csv(self.work_dir / "d.csv", data_muons)
        kgrid = grid(0.2, step=0.01, n=25)
        res, out = self.fit(d, self.weighted_csv("t-exp.csv", rows), kgrid)
        self.assertEqual(res.returncode, 1, res.stdout[-800:])
        self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"])
        self.assertIsNone(out["kappa_per_tev"])
        self.assertIsNone(out["sagitta_constraint_argv"])
        noise = out["template_step_noise"]
        self.assertEqual(noise["weights"], "unequal")
        self.assertNotIn("common_weight", noise)
        sw, sw2 = sum(w for _, _, w in rows), sum(w * w for _, _, w in rows)
        self.assertAlmostEqual(noise["effective_entries"] / (sw * sw / sw2), 1.0, delta=1e-9)
        p = out["parabola"]
        self.assertTrue(noise["kappa_sd_per_tev"] > 0.3 * p["a"] ** -0.5 or noise["error_sd_fraction"] > 0.1, noise)
        reason = next(r for r in out["reasons"] if "step function of kappa" in r)
        self.assertIn("unequal weights", reason)
        # oracle (1): increments of the test-side chi2 over 0.001/TeV steps around the parabola's minimum
        k0 = -p["b"] / (2 * p["a"])
        ks = [k0 + 0.001 * j for j in range(-60, 61)]
        cs = [oracle_chi2(data_muons, rows, k) for k in ks]
        x0 = sum(ks) / len(ks)
        u = [k - x0 for k in ks]
        m = [[sum(v ** (i + j) for v in u) for j in range(3)] for i in range(3)]
        coef = _solve(m, [sum(c * v ** i for v, c in zip(u, cs)) for i in range(3)])
        resid = [c - (coef[0] + coef[1] * v + coef[2] * v * v) for v, c in zip(u, cs)]
        inc = [b - a for a, b in zip(resid, resid[1:])]
        mean = sum(inc) / len(inc)
        d_emp = sum((x - mean) ** 2 for x in inc) / (len(inc) - 1) / 0.001
        self.assertLess(abs(math.log(noise["d_per_tev"] / d_emp)), math.log(1.6), (noise["d_per_tev"], d_emp))
        # the verifier's weights, uniform in [0.5, 1.5]
        res, out = self.fit(d, self.weighted_csv("t-u.csv", noisy_weighted_rows()), kgrid)
        self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"], res.stdout[-800:])
        self.assertEqual(out["template_step_noise"]["weights"], "unequal")
        # control: the exact template, a lattice: passes the check
        res, out = self.fit(d, self.weighted_csv("exact.csv", asimov_cosmic_template()), kgrid)
        self.assertEqual(out["status_set"], ["converged"], res.stdout[-800:])
        self.assert_lattice_passes(out)

    def test_weighted_random_template_pulls_over_toys(self):
        """H-KAPPA-WR: 40 toys (2000 muons, kappa 0.2), each against a fresh template of 20000 random entries with
        weights uniform in [0.5, 1.5], on a 0.01/TeV grid. General result: a correct error gives pulls of unit
        width; pulls from the reported parabola are far wider (negative control), and the tool must refuse at least
        90% of the fits (as for the unweighted template of the same size)."""
        n = 40

        def toy(k):
            d = muons_csv(self.work_dir / f"d{k}.csv", cosmic_rows(2000, 3000 + k, kappa=0.2))
            rw = random.Random(6000 + k)
            t = self.weighted_csv(f"t{k}.csv", [(q, pt, rw.uniform(0.5, 1.5)) for q, pt in cosmic_rows(20000, 5000 + k)])
            return self.fit(d, t, grid(0.2, step=0.01, n=25))

        results = over_toys(self, toy, n)
        pulls, refused = [], 0
        for res, out in results:
            p = out["parabola"]
            self.assertGreater(p["a"], 0, res.stdout[-800:])
            pulls.append((-p["b"] / (2 * p["a"]) - 0.2) * math.sqrt(p["a"]))
            refused += out["kappa_per_tev"] is None
        mean = sum(pulls) / n
        width = math.sqrt(sum((x - mean) ** 2 for x in pulls) / (n - 1))
        self.assertGreaterEqual(refused, 0.9 * n, (refused, width))
        self.assertGreater(width, 1.5, width)

    def test_lattice_template_order_and_split_cells_unchanged(self):
        """H-KAPPA-WR: an exact template is recognised as a lattice whatever its row order, and when each cell is
        written as two rows of half its weight (equal values twice): converged and passing the lattice check
        (H-KAPPA-SL), kappa and error within 1e-9 relative of the template as written (property)."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3001, kappa=0.2))
        rows = asimov_cosmic_template()
        kgrid = grid(0.2, step=0.01, n=25)
        _, ref = self.fit(d, self.weighted_csv("t0.csv", rows), kgrid)
        shuffled = rows[:]
        random.Random(3).shuffle(shuffled)
        split = [r for q, pt, w in rows for r in ((q, pt, 0.5 * w), (q, pt, 0.5 * w))]
        for name, variant in (("shuffled", shuffled), ("split", split)):
            res, out = self.fit(d, self.weighted_csv(f"t-{name}.csv", variant), kgrid)
            self.assertEqual(out["status_set"], ["converged"], (name, res.stdout[-800:]))
            self.assert_lattice_passes(out, name)
            for key in ("kappa_per_tev", "kappa_uncertainty_per_tev"):
                self.assertAlmostEqual(out[key] / ref[key], 1.0, delta=1e-9, msg=(name, key))

    def binned_csv(self, name, rows, cell, lo=-6.5):
        """A fine histogram of a sample (H-KAPPA-SL): rows (q, pT) or (q, pT, weight) filled into q/pT cells of width
        cell (1/TeV) from lo, one weighted row per non-empty cell at its centre (weights: sums, counts if unweighted)."""
        sums = {}
        for r in rows:
            i = math.floor((r[0] * 1000.0 / r[1] - lo) / cell)
            sums[i] = sums.get(i, 0.0) + (r[2] if len(r) == 3 else 1.0)
        out = []
        for i in sorted(sums):
            x = lo + (i + 0.5) * cell
            out.append((1 if x > 0 else -1, 1000.0 / abs(x), sums[i]))
        return self.weighted_csv(name, out)

    def test_sampled_lattice_refused_with_its_step_noise(self):
        """H-KAPPA-SL (V-H-KAPPA-WR-1): a sample filled into 0.001/TeV cells is a regular lattice, but its cell
        weights scatter like the entries they hold, so chi2 has the same steps. At the parent the cells were taken as
        an exact template and converged with no check (the verifier's binned samples: pull widths 1.55 and 1.72). Two
        samples: cosmic_rows(100000, 8) unweighted (cell weights are counts) and with weights 0.2 x Exp(1); both
        refused with template-step-noise, block weights 'lattice'. Oracles: (1) invariant: the cells carry
        the step noise of the entries they hold, so d_per_tev, kappa_sd_per_tev and error_sd_fraction are those the
        tool reports for the same sample written as rows (the H-KAPPA2 / H-KAPPA-WR branches, validated against the
        test-side chi2 increments) within 15%; with a kappa step equal to the cell width the test-side chi2 increments
        of rows and cells are the same numbers, so a direct increment oracle adds nothing for cells; (2)
        effective_entries against the sample's own (sum w)^2 / sum w^2 within 15% (compound Poisson cells: a cell's
        variance is the sum of its entries' squared weights, PDG 2026 Probability sec. 39.2), where the cell
        weights taken as entries would give 12 and 6.7 times fewer."""
        data_muons = cosmic_rows(2000, 3000, kappa=0.2)
        d = muons_csv(self.work_dir / "d.csv", data_muons)
        kgrid = grid(0.2, step=0.01, n=25)
        base = cosmic_rows(100000, 8)
        rw = random.Random(11)
        samples = {"unit": [(q, pt, 1.0) for q, pt in base],
                   "exp": [(q, pt, rw.expovariate(5.0)) for q, pt in base]}
        for name, rows in samples.items():
            as_rows = muons_csv(self.work_dir / f"r-{name}.csv", base) if name == "unit" else \
                self.weighted_csv(f"r-{name}.csv", rows)
            _, ref = self.fit(d, as_rows, kgrid)
            self.assertIn("template_step_noise", ref, name)
            t = self.binned_csv(f"t-{name}.csv", base if name == "unit" else rows, 0.001)
            res, out = self.fit(d, t, kgrid)
            self.assertEqual(res.returncode, 1, (name, res.stdout[-800:]))
            self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"], name)
            self.assertIsNone(out["kappa_per_tev"])
            noise = out["template_step_noise"]
            self.assertEqual(noise["weights"], "lattice", name)
            reason = next(r for r in out["reasons"] if "step function of kappa" in r)
            self.assertIn("lattice cells", reason)
            for key in ("d_per_tev", "kappa_sd_per_tev", "error_sd_fraction"):
                self.assertLess(abs(math.log(noise[key] / ref["template_step_noise"][key])), math.log(1.15),
                                (name, key, noise[key], ref["template_step_noise"][key]))
            sw, sw2 = sum(w for _, _, w in rows), sum(w * w for _, _, w in rows)
            self.assertLess(abs(math.log(noise["effective_entries"] / (sw * sw / sw2))), math.log(1.15),
                            (name, noise["effective_entries"], sw * sw / sw2))
            # the same cells, each written as two rows of half its weight: rows of one site are one cell
            split = [(int(q), float(pt), 0.5 * float(w)) for q, pt, w in
                     (line.split(",") for line in t.read_text(encoding="utf-8").splitlines()[2:]) for _ in range(2)]
            _, out2 = self.fit(d, self.weighted_csv(f"t-{name}-split.csv", split), kgrid)
            self.assertAlmostEqual(out2["template_step_noise"]["effective_entries"] / noise["effective_entries"], 1.0,
                                   delta=1e-9, msg=name)

    def test_sparse_sampled_lattice_variance_counts_empty_neighbours(self):
        """H-KAPPA-SL: a sample of 20000 muons (weights uniform in [0.5, 1.5]) in 0.0005/TeV cells holds about one
        entry per cell or fewer, and the empty cells are not written. The cells' total variance is the sample's sum of
        squared weights (compound Poisson), so effective_entries must be (sum w)^2 / sum w^2 of the sample within 15%;
        it is only if the empty neighbours of the written cells count as cells of weight 0 (without them about 1.5
        times too many). Converged fits are refused with weights 'lattice'."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3000, kappa=0.2))
        rw = random.Random(1)
        rows = [(q, pt, rw.uniform(0.5, 1.5)) for q, pt in cosmic_rows(20000, 5000)]
        res, out = self.fit(d, self.binned_csv("t-sparse.csv", rows, 0.0005), grid(0.2, step=0.01, n=25))
        self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"], res.stdout[-800:])
        noise = out["template_step_noise"]
        self.assertEqual(noise["weights"], "lattice")
        sw, sw2 = sum(w for _, _, w in rows), sum(w * w for _, _, w in rows)
        self.assertLess(abs(math.log(noise["effective_entries"] / (sw * sw / sw2))), math.log(1.15),
                        (noise["effective_entries"], sw * sw / sw2))

    def test_zero_filled_sparse_sample_refused(self):
        """V-H-KAPPA-SL-1: a sparse sample written as a full histogram, every empty cell a row of weight 0 (20000
        muons in 0.00005/TeV cells over [-6.5, 6.5), 260000 rows, about 0.08 entries per row). At e6395454f the zero
        rows counted as cells and the classification of e6395454f took the lattice as exact (verifier: converged,
        0.1559 +- 0.0258 against truth 0.12; toy pull widths 3.6 to 4.9). Every lattice is checked: unit and uniform
        [0.5, 1.5] weights are refused with weights 'lattice'. Control: an exact template whose cells are truly 0
        beyond its support (the Asimov cells written out to +-8/TeV with rows of weight 0) passes, kappa and error
        equal to the template without the zero rows within 1e-12 relative."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3000, kappa=0.2))
        kgrid = grid(0.2, step=0.01, n=25)
        cell, lo, ncell = 0.00005, -6.5, 260000
        for name in ("unit", "uniform"):
            rw = random.Random(21)
            sums = [0.0] * ncell
            for q, pt in cosmic_rows(20000, 77):
                i = math.floor((q * 1000.0 / pt - lo) / cell)
                if 0 <= i < ncell:
                    sums[i] += 1.0 if name == "unit" else rw.uniform(0.5, 1.5)
            rows = []
            for i, w in enumerate(sums):
                x = lo + (i + 0.5) * cell
                rows.append((1 if x > 0 else -1, 1000.0 / abs(x), w))
            res, out = self.fit(d, self.weighted_csv(f"t-zero-{name}.csv", rows), kgrid)
            self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"], (name, res.stdout[-800:]))
            self.assertEqual(out["template_step_noise"]["weights"], "lattice", name)
        exact = asimov_cosmic_template(h=0.002)
        padded = list(exact)
        for k in range(1, 1001):
            for x in (-6.0 - (k - 0.5) * 0.002, 6.0 + (k - 0.5) * 0.002):
                padded.append((1 if x > 0 else -1, 1000.0 / abs(x), 0.0))
        _, ref = self.fit(d, self.weighted_csv("t-exact.csv", exact), kgrid)
        res, out = self.fit(d, self.weighted_csv("t-exact-zeros.csv", padded), kgrid)
        self.assertEqual(out["status_set"], ["converged"], res.stdout[-800:])
        self.assert_lattice_passes(out)
        for key in ("kappa_per_tev", "kappa_uncertainty_per_tev"):
            self.assertAlmostEqual(out[key] / ref[key], 1.0, delta=1e-12, msg=key)

    def test_sparse_sample_with_a_floor_or_pedestal_refused(self):
        """V-H-KAPPA-SL-6: the sparse full histogram of test_zero_filled_sparse_sample_refused (20000 muons,
        weights uniform in [0.5, 1.5], 0.00005/TeV cells) with its empty cells written as a small non-zero weight
        (1e-300 or 1e-6) or with a pedestal of 1e-3 added to every cell. Runs of equal fills have second differences
        of exactly 0; at 6581ed33c they counted as smooth, so the lattice was taken as exact and converged (verifier:
        0.1559 +- 0.0258 against truth 0.12; toy pull widths 3.26 to 3.71). Every lattice is checked: each is refused
        with weights 'lattice'. Control: the Asimov cells with a constant pedestal of 1e-3 of their peak, written out
        to +-8/TeV, pass the check."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3000, kappa=0.2))
        kgrid = grid(0.2, step=0.01, n=25)
        cell, lo, ncell = 0.00005, -6.5, 260000
        rw = random.Random(21)
        sums = [0.0] * ncell
        for q, pt in cosmic_rows(20000, 77):
            i = math.floor((q * 1000.0 / pt - lo) / cell)
            if 0 <= i < ncell:
                sums[i] += rw.uniform(0.5, 1.5)
        fills = (("floor 1e-300", lambda w: w if w > 0 else 1e-300),
                 ("floor 1e-6", lambda w: w if w > 0 else 1e-6),
                 ("pedestal 1e-3", lambda w: w + 1e-3))
        for name, fill in fills:
            rows = []
            for i, w in enumerate(sums):
                x = lo + (i + 0.5) * cell
                rows.append((1 if x > 0 else -1, 1000.0 / abs(x), fill(w)))
            res, out = self.fit(d, self.weighted_csv("t-floor.csv", rows), kgrid)
            self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"], (name, res.stdout[-800:]))
            self.assertEqual(out["template_step_noise"]["weights"], "lattice", name)
        exact = asimov_cosmic_template(h=0.002)
        ped = 1e-3 * max(w for _, _, w in exact)
        rows = [(q, pt, w + ped) for q, pt, w in exact]
        for k in range(1, 1001):
            for x in (-6.0 - (k - 0.5) * 0.002, 6.0 + (k - 0.5) * 0.002):
                rows.append((1 if x > 0 else -1, 1000.0 / abs(x), ped))
        res, out = self.fit(d, self.weighted_csv("t-exact-pedestal.csv", rows), kgrid)
        self.assertEqual(out["status_set"], ["converged"], res.stdout[-800:])
        self.assert_lattice_passes(out)

    def test_sparse_unit_cells_refused(self):
        """V-H-KAPPA-SL-5: unit samples of 3000 muons in 0.001/TeV cells (empty cells not written) hold about one
        entry per cell; integer counts tie (1, 1, 1). Three such samples (seeds 15, 42, 120) looked smooth to the
        sign-change classification of cdfac4a0f and were refused there only by its triplet rule. Every lattice is
        checked: they are refused with weights 'lattice'. At the parent they converge."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3000, kappa=0.2))
        for seed in (15, 42, 120):
            res, out = self.fit(d, self.binned_csv(f"t{seed}.csv", cosmic_rows(3000, seed), 0.001),
                                grid(0.2, step=0.01, n=25))
            self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"], (seed, res.stdout[-800:]))
            self.assertEqual(out["template_step_noise"]["weights"], "lattice", seed)

    def test_exact_lattice_with_a_linear_pedestal_passes(self):
        """H-KAPPA-SL (property): the Asimov cells on 0.002/TeV plus a small linear pedestal (0.02 (1 + x/24) per
        cell over [-12, 12)/TeV, 0.24% of the template). Where only the pedestal is left, the second differences are
        floating-point rounding (about 1e-17 of the cells) and add no measurable variance: the template passes the
        lattice check and converges."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3001, kappa=0.2))
        h = 0.002
        cells = {round(q * 1000.0 / pt / h - 0.5): w for q, pt, w in asimov_cosmic_template(h=h)}
        rows = []
        for i in range(round(-12 / h), round(12 / h)):
            x = (i + 0.5) * h
            rows.append((1 if x > 0 else -1, 1000.0 / abs(x), cells.get(i, 0.0) + 0.02 * (1 + x / 24.0)))
        res, out = self.fit(d, self.weighted_csv("t-pedestal.csv", rows), grid(0.2, step=0.01, n=25))
        self.assertEqual(out["status_set"], ["converged"], res.stdout[-800:])
        self.assert_lattice_passes(out)

    def test_sampled_lattice_pulls_over_toys(self):
        """H-KAPPA-SL: 40 toys (2000 muons, kappa 0.2), each against a fresh sample of 20000 muons with weights
        uniform in [0.5, 1.5] filled into 0.002/TeV cells, on a 0.01/TeV grid. General result: a correct error gives
        pulls of unit width; pulls from the reported parabola are far wider (negative control), and the tool must
        refuse at least 90% of the fits (as for the same sample as rows). At the parent the cells were not checked."""
        n = 40

        def toy(k):
            d = muons_csv(self.work_dir / f"d{k}.csv", cosmic_rows(2000, 3000 + k, kappa=0.2))
            rw = random.Random(6000 + k)
            t = self.binned_csv(f"t{k}.csv", [(q, pt, rw.uniform(0.5, 1.5)) for q, pt in cosmic_rows(20000, 5000 + k)],
                                0.002)
            return self.fit(d, t, grid(0.2, step=0.01, n=25))

        results = over_toys(self, toy, n)
        pulls, refused = [], 0
        for res, out in results:
            p = out["parabola"]
            self.assertGreater(p["a"], 0, res.stdout[-800:])
            pulls.append((-p["b"] / (2 * p["a"]) - 0.2) * math.sqrt(p["a"]))
            refused += out["kappa_per_tev"] is None
        mean = sum(pulls) / n
        width = math.sqrt(sum((x - mean) ** 2 for x in pulls) / (n - 1))
        self.assertGreaterEqual(refused, 0.9 * n, (refused, width))
        self.assertGreater(width, 1.5, width)

    def test_exact_lattices_pass_the_check(self):
        """H-KAPPA-SL (property, always-check rule): exact (expected-value) lattices are checked like any lattice and
        pass with a predicted scatter far inside the limits, their kappa and error those of the parent: the Asimov
        template on spacings 0.002 and 0.025/TeV, as written and with its total scaled by 1e-6 and 1e6 (kappa and
        error within 1e-9 relative of the template as written). Fail-closed: the same cells with every 7th cell
        removed are refused (the missing cells count as scatter of their full weight; at the parent they converged)."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3001, kappa=0.2))
        kgrid = grid(0.2, step=0.01, n=25)
        for h in (0.002, 0.025):
            rows = asimov_cosmic_template(h=h)
            res, ref = self.fit(d, self.weighted_csv(f"t{h}.csv", rows), kgrid)
            self.assert_lattice_passes(ref, (h, res.stdout[-800:]))
            holes = [r for i, r in enumerate(rows) if i % 7]
            res, out = self.fit(d, self.weighted_csv(f"t{h}-holes.csv", holes), kgrid)
            self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"],
                             (h, "holes", res.stdout[-800:]))
            for scale in (1e-6, 1e6):
                res, out = self.fit(d, self.weighted_csv(f"t{h}-{scale}.csv", [(q, pt, w * scale) for q, pt, w in rows]),
                                    kgrid)
                self.assert_lattice_passes(out, (h, scale))
                for key in ("kappa_per_tev", "kappa_uncertainty_per_tev"):
                    self.assertAlmostEqual(out[key] / ref[key], 1.0, delta=1e-9, msg=(h, scale, key))

    def test_sparse_sample_on_a_smooth_underlay_refused(self):
        """V-H-KAPPA-SL-7: the sparse full histogram of the floor test (20000 muons, weights uniform in [0.5, 1.5],
        0.00005/TeV cells) on underlays that are smooth but not one repeated value: a floor of 1e-6 with relative
        jitter 1e-12, a linear pedestal 1e-3 (1 + x/13), and the sample plus a smooth exact cosmic shape of 1% of its
        weight. At d14b5d99c each was taken as exact and converged (verifier: about 0.156 +- 0.025 against truth 0.12;
        toy pull widths 2.84 to 3.09). Every lattice is checked, so the sample's cells count by their size: each is
        refused with template-step-noise, block weights 'lattice'."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3000, kappa=0.2))
        kgrid = grid(0.2, step=0.01, n=25)
        cell, lo, ncell = 0.00005, -6.5, 260000
        rw = random.Random(21)
        sums = [0.0] * ncell
        for q, pt in cosmic_rows(20000, 77):
            i = math.floor((q * 1000.0 / pt - lo) / cell)
            if 0 <= i < ncell:
                sums[i] += rw.uniform(0.5, 1.5)
        shape = {round(q * 1000.0 / pt / 0.002 - 0.5): w for q, pt, w in asimov_cosmic_template(h=0.002)}
        total = sum(sums)
        rj = random.Random(5)
        underlays = (("jittered floor", lambda i, x, w: w if w > 0 else 1e-6 * (1 + 1e-12 * rj.random())),
                     ("linear pedestal", lambda i, x, w: w + 1e-3 * (1 + x / 13.0)),
                     ("plus 1% exact shape", lambda i, x, w: w + 0.01 * total * shape.get(math.floor(x / 0.002), 0.0)
                      / 100000.0 * cell / 0.002))
        for name, f in underlays:
            rows = []
            for i, w in enumerate(sums):
                x = lo + (i + 0.5) * cell
                v = f(i, x, w)
                if v > 0:
                    rows.append((1 if x > 0 else -1, 1000.0 / abs(x), v))
            res, out = self.fit(d, self.weighted_csv("t-underlay.csv", rows), kgrid)
            self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"], (name, res.stdout[-800:]))
            self.assertEqual(out["template_step_noise"]["weights"], "lattice", name)


    def smoothed_cells(self, kind):
        """H-KAPPA-TA: cosmic_rows(100000, 8) with weights uniform in [0.5, 1.5] (seed 11) filled into 0.001/TeV cells
        and written after a Gaussian kernel of 2 cells ('gauss_2cells', +-8 cells) or as 0.01/TeV cells linearly
        interpolated onto the 0.001/TeV lattice ('interpolated'); also returns the sample as rows."""
        rw = random.Random(11)
        sample = [(q, pt, rw.uniform(0.5, 1.5)) for q, pt in cosmic_rows(100000, 8)]
        lo = -6.5

        def fill(cell):
            sums = {}
            for q, pt, w in sample:
                i = math.floor((q * 1000.0 / pt - lo) / cell)
                sums[i] = sums.get(i, 0.0) + w
            return sums
        fine = fill(0.001)
        first, last = min(fine) - 10, max(fine) + 10
        if kind == "gauss_2cells":
            kern = [math.exp(-0.5 * (r / 2.0) ** 2) for r in range(-8, 9)]
            cells = {i: sum(k * fine.get(i + r - 8, 0.0) for r, k in enumerate(kern)) / sum(kern)
                     for i in range(first, last + 1)}
        else:
            coarse = fill(0.01)
            cells = {}
            for i in range(first, last + 1):
                u = (i + 0.5) / 10.0 - 0.5   # position in coarse-cell units, centres at integers
                j = math.floor(u)
                cells[i] = ((1.0 - (u - j)) * coarse.get(j, 0.0) + (u - j) * coarse.get(j + 1, 0.0)) / 10.0
        rows = []
        for i in sorted(cells):
            x = lo + (i + 0.5) * 0.001
            if cells[i] > 0:
                rows.append((1 if x > 0 else -1, 1000.0 / abs(x), cells[i]))
        return self.weighted_csv(f"t-{kind}.csv", rows), sample

    def test_smoothed_sample_refused_by_the_chi2_roughness(self):
        """H-KAPPA-TA (V-H-KAPPA-SL-10, issue H-KAPPA-TEMPLATE-AGNOSTIC): a sample smoothed or interpolated onto a
        finer lattice before it is written shares its scatter between neighbouring cells, so the lattice check
        (d^2 / 6, independent cells) sees a smooth template, while chi2 keeps the random walk of the entries on the
        scale of the fit points. At the parent both converged (no chi2_roughness block). Now the step noise measured
        on chi2 itself refuses them: template-step-noise, the lattice block itself within its limits (the model is
        blind), the reason naming chi2. Oracles: (1) independent implementation: the test-side chi2 (oracle_chi2) at
        kappa 0.001/TeV apart (whole cells) over the block's window around the minimum, its second differences over
        0.01/TeV (the fit-point spacing), a cubic in kappa removed, mean square over 2 x 0.01 (a random walk of
        variance D per 1/TeV gives 2 D L), referred to the minimum by the block's window_over_minimum (checked in
        test_chi2_roughness_numbers_reproduced): the d_measured the tool reports, within a factor 1.6; (2) invariant:
        smoothing keeps
        the sample's random walk on scales longer than the kernel, so d_measured is of the order of the step variance
        the tool predicts for the same sample written as rows (validated against
        the chi2 increments since H-KAPPA2): between 0.2 and 2 times it for the Gaussian kernel (the interpolation
        from 0.01/TeV cells, as long as the fit-point spacing, removes most of it: about 0.1, still over 100 times
        the lattice model's D, and that fit is refused by the error-scatter limit alone), while the lattice block's
        own D is below a hundredth of it. At the parent: 0.1945 +- 0.0300 and 0.1914 +- 0.0279/TeV, converged."""
        data_muons = cosmic_rows(2000, 3000, kappa=0.2)
        d = muons_csv(self.work_dir / "d.csv", data_muons)
        kgrid = grid(0.2, step=0.01, n=25)
        for kind in ("gauss_2cells", "interpolated"):
            t, sample = self.smoothed_cells(kind)
            res, out = self.fit(d, t, kgrid)
            self.assertEqual(res.returncode, 1, (kind, res.stdout[-800:]))
            self.assertEqual(out["status_set"], ["not-converged", "template-step-noise"], kind)
            self.assertIsNone(out["kappa_per_tev"])
            noise, rough = out["template_step_noise"], out["chi2_roughness"]
            self.assertEqual(noise["weights"], "lattice", kind)
            err = out["parabola"]["a"] ** -0.5
            self.assertLessEqual(noise["kappa_sd_per_tev"], 0.3 * err, (kind, noise))
            self.assertLessEqual(noise["error_sd_fraction"], 0.1, (kind, noise))
            self.assertTrue(rough["model_excluded"], (kind, rough))
            self.assertGreater(rough["d_lower_per_tev"], noise["d_per_tev"], (kind, rough))
            self.assertTrue(rough["kappa_sd_per_tev"] > 0.3 * err or rough["error_sd_fraction"] > 0.1, (kind, rough))
            self.assertTrue(any(r.startswith("chi2 itself is not smooth") for r in out["reasons"]), out["reasons"])
            # oracle (1): test-side chi2 increments over the fit-point spacing
            p = out["parabola"]
            k0 = -p["b"] / (2 * p["a"])
            rows = [(int(q), float(pt), float(w)) for q, pt, w in
                    (line.split(",") for line in t.read_text(encoding="utf-8").splitlines()[2:])]
            n_half = int(round((rough["window_per_tev"][1] - rough["window_per_tev"][0]) / 0.002))
            ks = [k0 + 0.001 * j for j in range(-n_half, n_half + 1)]
            cs = [oracle_chi2(data_muons, rows, k) for k in ks]
            d2 = [cs[i + 10] - 2 * cs[i] + cs[i - 10] for i in range(10, len(cs) - 10)]
            u = [ks[i] - k0 for i in range(10, len(cs) - 10)]
            m = [[sum(v ** (i + j) for v in u) for j in range(4)] for i in range(4)]
            coef = _solve(m, [sum(c * v ** i for v, c in zip(u, d2)) for i in range(4)])
            resid = [c - sum(coef[i] * v ** i for i in range(4)) for v, c in zip(u, d2)]
            d_emp = sum(x * x for x in resid) / (len(resid) - 4) / (2 * 0.01) / rough["window_over_minimum"]
            self.assertLess(abs(math.log(rough["d_measured_per_tev"] / d_emp)), math.log(1.6),
                            (kind, rough["d_measured_per_tev"], d_emp))
            # oracle (2): the sample as rows
            _, ref = self.fit(d, self.weighted_csv(f"r-{kind}.csv", sample), kgrid)
            d_rows = ref["template_step_noise"]["d_per_tev"]
            if kind == "gauss_2cells":
                self.assertTrue(0.2 * d_rows < rough["d_measured_per_tev"] < 2.0 * d_rows,
                                (kind, rough["d_measured_per_tev"], d_rows))
            else:   # the error limit alone refuses it (the kappa scatter is inside its limit)
                self.assertLessEqual(rough["kappa_sd_per_tev"], 0.3 * err, (kind, rough))
                self.assertGreater(rough["error_sd_fraction"], 0.1, (kind, rough))
                self.assertGreater(rough["d_measured_per_tev"], 100 * noise["d_per_tev"], (kind, rough))
            self.assertLess(noise["d_per_tev"], 0.01 * d_rows, (kind, noise["d_per_tev"], d_rows))

    def test_chi2_roughness_numbers_reproduced(self):
        """H-KAPPA-TA (independent implementation of the reported numbers): for the Gaussian-smoothed sample of
        test_smoothed_sample_refused_by_the_chi2_roughness the test recomputes, from the block's own scan points
        (window start, step, lag), (1) d_measured: the test-side chi2 (oracle_chi2) at those points, second
        differences at the lag, a degree-6 polynomial removed by normal equations, sum of squares over tr(P C P) (C
        the covariance of the second differences of a unit random walk, P the projection off the polynomial),
        referred to the minimum by the walk shape (the step variance of a walk following the template's weight, at
        the window's lag points over its value at the minimum: window_over_minimum, 1e-4); (2)
        dof = tr(P C P)^2 / tr((P C P)^2) (Satterthwaite); (3) the bounds d / q from the Wilson-Hilferty quantiles of
        chi2_dof / dof at z = 3.09; (4) the propagated scatter is the upper bound's: the reported kappa and error
        scatter over the model's, both from the same parabola, are sqrt(d_upper / d_model) (a random walk's scatter
        grows as sqrt(D)). All within 1e-6 relative (1e-4 for d_measured, whose chi2 the two codes histogram
        differently). At the parent there is no block."""
        data_muons = cosmic_rows(2000, 3000, kappa=0.2)
        d = muons_csv(self.work_dir / "d.csv", data_muons)
        t, _ = self.smoothed_cells("gauss_2cells")
        _, out = self.fit(d, t, grid(0.2, step=0.01, n=25))
        rough, noise = out["chi2_roughness"], out["template_step_noise"]
        rows = [(int(q), float(pt), float(w)) for q, pt, w in
                (line.split(",") for line in t.read_text(encoding="utf-8").splitlines()[2:])]
        step, lo = rough["step_per_tev"], rough["window_per_tev"][0]
        m = int(round(rough["lag_per_tev"] / step))
        ys = [oracle_chi2(data_muons, rows, lo + step * j) for j in range(rough["points"])]
        dd = [ys[j + m] - 2 * ys[j] + ys[j - m] for j in range(m, len(ys) - m)]
        n, deg = len(dd), 6
        u = [2.0 * j / (n - 1) - 1.0 for j in range(n)]
        xtx = [[sum(v ** (a + b) for v in u) for b in range(deg + 1)] for a in range(deg + 1)]
        inv = [_solve(xtx, [1.0 if k == a else 0.0 for k in range(deg + 1)]) for a in range(deg + 1)]
        proj = [[(1.0 if i == j else 0.0) - sum(u[i] ** a * inv[a][b] * u[j] ** b for a in range(deg + 1)
                                               for b in range(deg + 1)) for j in range(n)] for i in range(n)]

        def tri(k):
            return step * max(0, m - abs(k))
        cov = [[2 * tri(i - j) - tri(i - j + m) - tri(i - j - m) for j in range(n)] for i in range(n)]
        pc = [[sum(proj[i][k] * cov[k][j] for k in range(n)) for j in range(n)] for i in range(n)]
        pcp = [[sum(pc[i][k] * proj[k][j] for k in range(n)) for j in range(n)] for i in range(n)]
        trace = sum(pcp[i][i] for i in range(n))
        resid = [sum(proj[i][k] * dd[k] for k in range(n)) for i in range(n)]
        d_test = sum(x * x for x in resid) / trace
        # the walk shape: D of a walk whose step variance follows the template's weight, at kappa and at the lag
        # points of the window (transcribed: sum over inner edges of the edge density times the squared jump of
        # n g, g = 1 - d^2 / s^2, n the per-sign normalisation)
        zero = EDGES.index(0.0)
        hd = [0.0] * (len(EDGES) - 1)
        for q, pt in data_muons:
            x = q * 1000.0 / pt
            if EDGES[0] <= x < EDGES[-1]:
                hd[bisect.bisect_right(EDGES, x) - 1] += 1.0

        def walk(k):
            hs = [0.0] * (len(EDGES) - 1)
            for q, pt, w in rows:
                x = q * 1000.0 / pt + k
                if EDGES[0] <= x < EDGES[-1]:
                    hs[bisect.bisect_right(EDGES, x) - 1] += w
            norm = [sum(hd[:zero]) / sum(hs[:zero]) if b < zero else sum(hd[zero:]) / sum(hs[zero:])
                    for b in range(len(hs))]
            ng = [norm[b] * (1.0 - hd[b] ** 2 / (hs[b] * norm[b]) ** 2) if hs[b] > 0 else 0.0 for b in range(len(hs))]
            return sum((hs[e - 1] + hs[e]) / (EDGES[e + 1] - EDGES[e - 1]) * (ng[e] - ng[e - 1]) ** 2
                       for e in range(1, len(hs)))
        half = (rough["points"] - 1) // 2
        k0 = lo + step * half
        at = [walk(k0 + step * j) for j in range(-half + m, half - m + 1, m)]
        ratio = sum(at) / len(at) / walk(k0)
        self.assertAlmostEqual(rough["window_over_minimum"] / ratio, 1.0, delta=1e-4)
        d_test /= ratio
        dof = trace * trace / sum(x * x for row in pcp for x in row)
        tt = 2.0 / (9.0 * dof)
        upper, lower = (1 - tt + 3.09 * math.sqrt(tt)) ** 3, (1 - tt - 3.09 * math.sqrt(tt)) ** 3
        self.assertAlmostEqual(rough["d_measured_per_tev"] / d_test, 1.0, delta=1e-4)
        self.assertAlmostEqual(rough["dof"] / dof, 1.0, delta=1e-6)
        self.assertAlmostEqual(rough["d_lower_per_tev"] / (rough["d_measured_per_tev"] / upper), 1.0, delta=1e-6)
        self.assertAlmostEqual(rough["d_upper_per_tev"] / (rough["d_measured_per_tev"] / lower), 1.0, delta=1e-6)
        expect = math.sqrt(rough["d_upper_per_tev"] / noise["d_per_tev"])
        self.assertAlmostEqual(rough["kappa_sd_per_tev"] / noise["kappa_sd_per_tev"] / expect, 1.0, delta=1e-6)
        self.assertAlmostEqual(rough["error_sd_fraction"] / noise["error_sd_fraction"] / expect, 1.0, delta=1e-6)

    def test_good_random_template_on_a_coarse_grid_kept(self):
        """H-KAPPA-TA rework (V-H-KAPPA-TA-1): a good random template (cosmic_rows(2000000, 77), counts in 0.0005/TeV
        cells, 5000 times the data) on grids of 0.025 and 0.03/TeV (not refined: steps about 0.4 of the error) passes
        the model, and the chi2 check keeps it: the scan reaches at most 3 errors (plus a step), and the step
        variance it measures there is referred to the minimum, so the model is not excluded; status converged,
        kappa within 3 errors of the injected 0.2. At a2a5ab800 the scan spanned +-12 grid steps (+-4.5 errors),
        where the steps of chi2 are larger than at the minimum, and both fits were refused with template-step-noise
        (the reason naming chi2)."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(400, 3102, kappa=0.2))
        t = self.binned_csv("t.csv", cosmic_rows(2000000, 77), 0.0005)
        for step in (0.025, 0.03):
            res, out = self.fit(d, t, grid(0.2, step=step, n=25))
            self.assertEqual(out["status_set"], ["converged"], (step, res.stdout[-800:]))
            self.assertFalse(out["refinement"]["refined"], step)
            rough = out["chi2_roughness"]
            err = out["kappa_uncertainty_per_tev"]
            self.assertFalse(rough["model_excluded"], (step, rough))
            self.assertLessEqual(rough["window_per_tev"][1] - out["kappa_per_tev"], 3 * err + rough["step_per_tev"],
                                 (step, rough))
            self.assertLess(abs(out["kappa_per_tev"] - 0.2), 3 * err, (step, out["kappa_per_tev"], err))

    def test_exact_lattices_unchanged_by_the_chi2_roughness(self):
        """H-KAPPA-TA (property): an exact (expected-value) lattice has a smooth chi2 at points a whole number of
        cells apart, so the measured roughness is far inside the limits and the fit keeps status, kappa and error
        (the parent's numbers: the check only adds the chi2_roughness block): the Asimov template on 0.002 and
        0.025/TeV cells on a 0.01/TeV grid (not refined; on 0.025/TeV cells, coarser than the fit-point spacing, the
        scan is widened at whole cells), and the 0.002/TeV cells on a 0.1/TeV grid (refined: fit points 0.2 of the
        error apart, not a whole number of cells). The scatter from the measured roughness's upper bound is below half
        the limits (kappa below 0.15 of the error, error below 0.05; at most 0.3 of them on 0.025/TeV cells in the
        H-KAPPA-TA calibration, 1964 fits); the step a whole number of cells. At the parent there is no block."""
        d = muons_csv(self.work_dir / "d.csv", cosmic_rows(2000, 3001, kappa=0.2))
        for h in (0.002, 0.025):
            t = self.weighted_csv(f"t{h}.csv", asimov_cosmic_template(h=h))
            for kgrid in ((grid(0.2, step=0.01, n=25), grid(0.23, step=0.1, n=9)) if h == 0.002 else
                          (grid(0.2, step=0.01, n=25),)):
                res, out = self.fit(d, t, kgrid)
                self.assert_lattice_passes(out, (h, kgrid[1] - kgrid[0], res.stdout[-800:]))
                rough = out["chi2_roughness"]
                err = out["kappa_uncertainty_per_tev"]
                self.assertLess(rough["kappa_sd_per_tev"], 0.15 * err, (h, rough))
                self.assertLess(rough["error_sd_fraction"], 0.05, (h, rough))
                cells = rough["step_per_tev"] / h
                self.assertAlmostEqual(cells, round(cells), delta=1e-6, msg=(h, rough))
                self.assertGreaterEqual(round(cells), 1)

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
