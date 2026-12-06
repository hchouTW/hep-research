"""T-RESFIT: calorimeter_resolution.py --shape-fit, the line-shape fits of resolution-shape-models.md (Tool hooks).

Oracles (independent of the module, which the oracle code never imports):
- the line shapes transcribed directly from the printed definitions: the Crystal Ball (Das, arXiv:1603.08591, eq. 1),
  GaussExp (eq. 2), ExpGaussExp (eq. 3) and the double-sided Crystal Ball (arXiv:2012.06888, sec. 6.1, eq. 4), in the
  printed form, not in the module's rewritten (1 + alpha s / n)^(-n) form; their normalizations and moments by
  composite Simpson quadrature written here;
- hand-computed widths of a ten-entry asymmetric sample (worked out in the comment of that test);
- the stage-base outputs of --fit and --evaluate, recorded as SHA-256 digests from the stage-base script
  (commit cd482753352f) before any edit, so those modes stay byte-identical.
Negative controls (fixed seeds below): a pure Gaussian fitted with cb_low and with dscb must give tail_unconstrained
and the generated width; floors not from a qualifying control, sideband or rate must give floor_from_tails (and a
10-entry one insufficient_entries); an unconverged fit (one-call limit) and a converged fit with two fully correlated
parameters must give fit_failed at every allowed threshold and minimizer setting tried. Each is paired with a
positive control that must pass, so a tool that always fails is caught.

Tolerances, fixed before the first run: densities and bin fractions 1e-6 relative (quadrature), the large-n limit
1e-4, the standard deviation 1e-4, pulls below 3, Gaussian effective sigmas within 5% of sigma (20,000 entries).
Seeds: 11 (Gaussian), 12 (Crystal Ball positive control), 13 (floors), 14 (late tail), 15 (mirror), 16 (widths).

Run from the plugin root: python3 -B -m unittest tests.skills.hep_detector.test_t_resfit_shape_fit
"""
import functools
import hashlib
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills" / "hep-detector" / "scripts" / "calorimeter_resolution.py"
ASSET = ROOT / "skills" / "hep-detector" / "assets" / "resolution-shape.example.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPT.parent))
import calorimeter_resolution as cr  # noqa: E402

TIMEOUT = 300


# ---------------------------------------------------------------- oracles: the printed definitions, transcribed
def oracle_cb(t, alpha, n):
    """Das eq. 1."""
    if t > -alpha:
        return math.exp(-0.5 * t * t)
    return (n / abs(alpha)) ** n * math.exp(-abs(alpha) ** 2 / 2) * (n / abs(alpha) - abs(alpha) - t) ** (-n)


def oracle_gaussexp(t, k):
    """Das eq. 2."""
    return math.exp(-0.5 * t * t) if t >= -k else math.exp(k * k / 2 + k * t)


def oracle_expgaussexp(t, kl, kh):
    """Das eq. 3."""
    if t <= -kl:
        return math.exp(kl * kl / 2 + kl * t)
    if t <= kh:
        return math.exp(-0.5 * t * t)
    return math.exp(kh * kh / 2 - kh * t)


def oracle_double_sided_cb(xi, al, nl, ar, nr):
    """arXiv:2012.06888 eq. 4 (N = 1)."""
    if -al <= xi <= ar:
        return math.exp(-xi * xi / 2)
    if xi < -al:
        return math.exp(-al * al / 2) * (al / nl * (nl / al - al - xi)) ** (-nl)
    return math.exp(-ar * ar / 2) * (ar / nr * (nr / ar - ar + xi)) ** (-nr)


def simpson(f, a, b, n=2000):
    n += n % 2
    h = (b - a) / n
    s = f(a) + f(b) + sum((4 if i % 2 else 2) * f(a + i * h) for i in range(1, n))
    return s * h / 3


def integral(f, a=-400.0, b=400.0):
    """Quadrature over [a, b], dense in the core."""
    pts = [a, -20.0, -10.0, 10.0, 20.0, b]
    return sum(simpson(f, u, v, 4000 if (u >= -10 and v <= 10) else 4000) for u, v in zip(pts, pts[1:]))


def cb_draws(rng, n, alpha, nn, mu=0.0, sigma=1.0, mirror=False):
    """Sampler written for the test from eq. 1: the tail weight e^(-a^2/2) n / (a (n - 1)) and the core weight
    sqrt(2 pi) Phi(alpha); in the tail, the inverse of the tail's own cumulative distribution."""
    core = math.sqrt(2 * math.pi) * 0.5 * (1 + math.erf(alpha / math.sqrt(2)))
    tail = math.exp(-alpha * alpha / 2) * nn / (alpha * (nn - 1))
    out = []
    while len(out) < n:
        if rng.random() < tail / (tail + core):
            u = rng.random()
            t = -alpha - (nn / alpha) * ((1 - u) ** (1 / (1 - nn)) - 1)
        else:
            t = rng.gauss(0, 1)
            if t <= -alpha:
                continue
        out.append(mu + sigma * (-t if mirror else t))
    return out


def check_ok_rule(case, statuses):
    """ok only when no other status is set, floor_from_sideband aside (Statuses)."""
    others = set(statuses) - {"ok", "floor_from_sideband"}
    case.assertEqual("ok" in statuses, not others, statuses)


def run_cli(*args):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          timeout=TIMEOUT)


def spec(values, model, **extra):
    out = {"unit": "GeV", "sample": {"values": values}, "model": model, "bootstrap": {"replicas": 0}}
    out.update(extra)
    return out


class DegenerateWidth(cr._CBFamily):
    """The test's model hook: a Gaussian whose width is sigma * w2, so sigma and w2 are fully correlated."""

    def __init__(self):
        super().__init__("gauss")
        self.name = "gauss_degenerate_width"
        self.names = ["N_s", "mu", "sigma", "w2"]
        self.kinds = dict(self.kinds, w2="shape")
        self.extra_defaults = {"w2": ((0.1, 10.0), 1.2)}

    def _p(self, p):
        q = dict(p)
        q["sigma"] = p["sigma"] * p["w2"]
        return q

    def valid(self, p):
        return p["w2"] > 0 and super().valid(self._p(p))

    def fractions(self, p, edges):
        return super().fractions(self._p(p), edges)

    def density(self, p, x):
        return super().density(self._p(p), x)


class LineShapesAgainstPrintedDefinitions(unittest.TestCase):
    MU, SIGMA = 0.3, 1.7

    def shapes(self):
        return [
            ("cb_low", {"alpha": 1.3, "n": 5.0}, lambda t: oracle_cb(t, 1.3, 5.0)),
            ("cb_high", {"alpha": 0.9, "n": 4.0}, lambda t: oracle_cb(-t, 0.9, 4.0)),
            ("gaussexp", {"k": 1.1}, lambda t: oracle_gaussexp(t, 1.1)),
            ("expgaussexp", {"k_L": 0.8, "k_H": 1.6}, lambda t: oracle_expgaussexp(t, 0.8, 1.6)),
            ("dscb", {"alpha_L": 1.2, "n_L": 6.0, "alpha_R": 1.9, "n_R": 4.5},
             lambda t: oracle_double_sided_cb(t, 1.2, 6.0, 1.9, 4.5)),
            ("gauss", {}, lambda t: math.exp(-0.5 * t * t)),
        ]

    def test_densities_and_bin_fractions(self):
        for name, extra, f in self.shapes():
            with self.subTest(model=name):
                model = cr._make_model(name, {}).prepare(1.0)
                p = dict(extra, N_s=1.0, mu=self.MU, sigma=self.SIGMA)
                norm = integral(f) * self.SIGMA
                for x in (-9.0, -4.0, -2.2, -1.0, 0.0, 0.3, 1.5, 2.6, 3.5, 8.0):
                    t = (x - self.MU) / self.SIGMA
                    self.assertAlmostEqual(model.density(p, x) / (f(t) / norm), 1.0, delta=1e-6)
                edges = [-12.0, -5.0, -2.0, -0.5, 0.4, 1.0, 2.5, 4.0, 11.0]
                fr = model.fractions(p, edges)
                for a, b, got in zip(edges, edges[1:], fr):
                    want = simpson(lambda x: f((x - self.MU) / self.SIGMA), a, b, 6000) / norm
                    self.assertAlmostEqual(got, want, delta=1e-6 * max(1.0, want))

    def test_value_and_first_derivative_continuous_at_each_join(self):
        for name, extra, _ in self.shapes():
            model = cr._make_model(name, {}).prepare(1.0)
            p = dict(extra, N_s=1.0, mu=self.MU, sigma=self.SIGMA)
            for side, xj in model.joins(p):
                with self.subTest(model=name, side=side):
                    h = 1e-5
                    left, right = model.density(p, xj - 1e-9), model.density(p, xj + 1e-9)
                    self.assertAlmostEqual(left / right, 1.0, delta=1e-6)
                    d_left = (model.density(p, xj - h) - model.density(p, xj - 2 * h)) / h
                    d_right = (model.density(p, xj + 2 * h) - model.density(p, xj + h)) / h
                    self.assertAlmostEqual(d_left, d_right, delta=1e-3 * max(abs(d_left), 1e-3))

    def test_large_n_limit_is_gaussexp(self):
        model = cr._make_model("cb_low", {}).prepare(1.0)
        p = {"N_s": 1.0, "mu": 0.0, "sigma": 1.0, "alpha": 1.4, "n": 1e7}
        norm = integral(lambda t: oracle_gaussexp(t, 1.4))
        for t in (-6.0, -3.0, -1.4, -0.5, 1.0):
            self.assertAlmostEqual(model.density(p, t) / (oracle_gaussexp(t, 1.4) / norm), 1.0, delta=1e-4)

    def test_standard_deviation_and_moment_rule(self):
        for name, extra, shape in self.shapes():
            if name == "cb_high":  # n = 6 so the variance is finite
                extra = {"alpha": 0.9, "n": 6.0}
                shape = functools.partial(lambda t, a, n: oracle_cb(-t, a, n), a=0.9, n=6.0)
            f = shape
            with self.subTest(model=name):
                model = cr._make_model(name, {}).prepare(1.0)
                p = dict(extra, N_s=1.0, mu=self.MU, sigma=self.SIGMA)
                m0 = integral(f)
                m1 = integral(lambda t: t * f(t)) / m0
                m2 = integral(lambda t: t * t * f(t)) / m0
                want = math.sqrt(m2 - m1 * m1) * self.SIGMA
                self.assertAlmostEqual(model.std(p) / want, 1.0, delta=1e-4)
        model = cr._make_model("cb_low", {}).prepare(1.0)
        self.assertIsNone(model.std({"N_s": 1.0, "mu": 0.0, "sigma": 1.0, "alpha": 1.0, "n": 3.0}))
        self.assertIsNone(model.std({"N_s": 1.0, "mu": 0.0, "sigma": 1.0, "alpha": 1.0, "n": 2.5}))

    def test_late_tail_model_normalized_and_smooth(self):
        model = cr._make_model("gauss_late_tail_const", {"g_late": {"kind": "exponential"}}).prepare(1.0)
        for sg, tau in ((1.0, 3.0), (0.5, 2.0), (2.0, 10.0)):
            p = {"N_s": 1.0, "mu": 0.0, "sigma_g": sg, "tau": tau, "c_r": 0.0}
            total = simpson(lambda r: model.density(p, r), -12 * sg, 0.0, 4000) + \
                simpson(lambda r: model.density(p, r), 0.0, 40 * tau, 40000)
            self.assertAlmostEqual(total, 1.0, delta=1e-6)
            r1 = math.sqrt(2 * math.pi) * sg
            self.assertAlmostEqual(model.joins(p)[0][1], r1, delta=1e-12)
            for xj in (0.0, r1):
                h = 1e-5
                self.assertAlmostEqual(model.density(p, xj - 1e-9) / model.density(p, xj + 1e-9), 1.0, delta=1e-6)
                d_left = (model.density(p, xj - h) - model.density(p, xj - 2 * h)) / h
                d_right = (model.density(p, xj + 2 * h) - model.density(p, xj + h)) / h
                self.assertAlmostEqual(d_left, d_right, delta=1e-3 * max(abs(d_left), 1e-2))
            # the tail beyond r_1 keeps its own normalization: exp(-r_1 / tau)
            self.assertAlmostEqual(simpson(lambda r: model.density(p, r), r1, 40 * tau, 40000),
                                   math.exp(-r1 / tau), delta=1e-6)


class EffectiveSigma(unittest.TestCase):
    def test_hand_computed_asymmetric_sample(self):
        # values 0..8 and 20, unit weights. Smallest interval: ceil(0.6827 * 10) = 7 entries, the windows 0-6, 1-7
        # and 2-8 are 6 wide, so 3.0. Central: midpoints (i + 0.5)/10; q84 = 7 + (Q84 - 0.75)/0.1, q16 = 1 +
        # (Q16 - 0.15)/0.1, so (6 + (Q84 - Q16 - 0.6)/0.1)/2. Half-sample mode: 0-4, then 0-2, then the middle of
        # three equally spaced points: 1. About 1, the 7th smallest |x - 1| is 5, so 5.0. Median 4.5; the tail
        # |x - 4.5| > 3 * central holds 20 alone: 0.1.
        pairs = [(float(v), 1.0) for v in (0, 1, 2, 3, 4, 5, 6, 7, 8, 20)]
        w = cr._sample_widths(pairs, 3.0)
        q84, q16 = 0.8413447460685429, 0.15865525393145707
        self.assertAlmostEqual(w["smallest"], 3.0, places=12)
        self.assertAlmostEqual(w["central"], (6 + (q84 - q16 - 0.6) / 0.1) / 2, places=12)
        self.assertAlmostEqual(w["mode"], 1.0, places=12)
        self.assertAlmostEqual(w["symmetric"], 5.0, places=12)
        self.assertAlmostEqual(w["median"], 4.5, places=12)
        self.assertAlmostEqual(w["tail_fraction"], 0.1, places=12)
        self.assertEqual(len({round(w[k], 9) for k in ("smallest", "central", "symmetric")}), 3)

    def test_gaussian_sample_all_three_equal_sigma(self):
        rng = random.Random(16)
        pairs = sorted((rng.gauss(0.0, 2.0), 1.0) for _ in range(20000))
        w = cr._sample_widths(pairs, 3.0)
        for key in ("smallest", "central", "symmetric"):
            self.assertAlmostEqual(w[key] / 2.0, 1.0, delta=0.05, msg=key)


class NegativeAndPositiveControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = random.Random(11)
        cls.gauss = [rng.gauss(0.0, 1.0) for _ in range(10000)]
        rng = random.Random(12)
        cls.cb = cb_draws(rng, 10000, 1.5, 5.0)

    def test_pure_gaussian_with_one_and_two_tails_is_tail_unconstrained(self):
        for model in ("cb_low", "dscb"):
            with self.subTest(model=model):
                r = cr.shape_fit(spec(self.gauss, model))
                self.assertIn("tail_unconstrained", r["statuses"])
                self.assertNotIn("ok", r["statuses"])
                self.assertNotIn("fit_failed", r["statuses"])
                self.assertFalse(r["passes"])
                sig = r["parameters"]["sigma"]
                self.assertLess(abs(sig["value"] - 1.0) / sig["uncertainty"], 3.0)
                check_ok_rule(self, r["statuses"])

    def test_pure_gaussian_cli_exits_1(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "gauss.json"
            path.write_text(json.dumps(spec(self.gauss, "cb_low")))
            proc = run_cli("--shape-fit", path)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertIs(out["ok"], False)
        self.assertEqual(out["status"], "failed")  # the run status; the labels follow the input-label rule
        self.assertEqual(out["status_labels"], ["unvalidated", "failed"])
        self.assertIn("tail_unconstrained", out["statuses"])

    def test_cb_positive_control_ok(self):
        r = cr.shape_fit(spec(self.cb, "cb_low", fixed={"n": 5.0},
                              fixed_sources={"n": {"source": "generated value of the control", "uncertainty": 0.0}}))
        self.assertEqual(r["statuses"], ["ok"])
        self.assertTrue(r["passes"])
        alpha = r["parameters"]["alpha"]
        self.assertLess(abs(alpha["value"] - 1.5) / alpha["uncertainty"], 3.0)
        self.assertTrue(r["parameters"]["n"]["fixed"])
        self.assertEqual(r["tail_sides"], ["low"])
        self.assertEqual(len(r["gof"]["tests"]), 2)
        self.assertIsNotNone(r["model_std"])

    def test_fixed_power_rules(self):
        base = spec(self.cb, "cb_low")
        r = cr.shape_fit(dict(base, fixed={"n": 3.0}, fixed_sources={"n": {"source": "a stated value", "uncertainty": 0.5}}))
        self.assertIn("moments_undefined", r["statuses"])
        self.assertIsNone(r["model_std"])
        self.assertEqual(len(r["systematics"]["fixed_parameter_variations"][0]["delta_core_sigma"]), 2)
        r = cr.shape_fit(dict(base, fixed={"n": 60.0}))  # unsourced, off the n grid
        self.assertIn("tail_unconstrained", r["statuses"])
        r = cr.shape_fit(dict(base, fixed={"n": 5.0}))  # unsourced, a grid point whose fit passes
        self.assertNotIn("tail_unconstrained", r["statuses"])

    def test_tail_unconstrained_alone_never_gives_ok(self):
        # an unsourced fixed alpha is the only status set; its sourced twin is the positive control
        r = cr.shape_fit(spec(self.cb, "cb_low", fixed={"alpha": 1.5}))
        self.assertEqual(r["statuses"], ["tail_unconstrained"])
        self.assertNotIn("ok", r["statuses"])
        self.assertFalse(r["ok"])
        self.assertFalse(r["passes"])
        r = cr.shape_fit(spec(self.cb, "cb_low", fixed={"alpha": 1.5},
                              fixed_sources={"alpha": {"source": "generated value of the control", "uncertainty": 0.0}}))
        self.assertEqual(r["statuses"], ["ok"])

    def test_fixed_value_outside_its_bounds_refused(self):
        bad = [({"n": 150.0}, None, "fixed.n = 150 lies outside its bounds [1.01, 100]: widen bounds.n"),
               ({"alpha": 6.0}, None, "fixed.alpha = 6 lies outside its bounds [0.05, 5]: widen bounds.alpha"),
               ({"sigma": 1000.0}, None, "fixed.sigma = 1000 lies outside its bounds"),
               ({"n": 30.0}, {"n": [1.01, 20.0]}, "fixed.n = 30 lies outside its bounds [1.01, 20]: widen bounds.n")]
        for fixed, bounds, message in bad:
            with self.subTest(fixed=fixed, bounds=bounds):
                extra = {"fixed": fixed}
                if bounds:
                    extra["bounds"] = bounds
                with self.assertRaises(cr.ShapeInputError) as ctx:
                    cr.shape_fit(spec(self.cb, "cb_low", **extra))
                self.assertIn(message, str(ctx.exception))
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "n150.json"
            path.write_text(json.dumps(spec(self.cb[:2000], "cb_low", fixed={"n": 150.0})))
            proc = run_cli("--shape-fit", path)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("widen bounds.n", json.loads(proc.stdout)["error"])
        # positive control: widened bounds, the fit runs at the fixed value it reports (not clipped to n = 100)
        wide = {"n": [1.01, 200.0]}
        r150 = cr.shape_fit(spec(self.cb, "cb_low", fixed={"n": 150.0}, bounds=wide))
        r100 = cr.shape_fit(spec(self.cb, "cb_low", fixed={"n": 100.0}, bounds=wide))
        self.assertEqual(r150["parameters"]["n"]["value"], 150.0)
        self.assertTrue(r150["parameters"]["n"]["fixed"])
        self.assertGreater(abs(r150["parameters"]["alpha"]["value"] - r100["parameters"]["alpha"]["value"]), 1e-3)
        # internally generated fixed values (the n grid up to 50) are not refused under narrower bounds
        r = cr.shape_fit(spec(self.cb, "cb_low", fixed={"n": 5.0}, bounds={"n": [1.01, 20.0]}, n_scan=True))
        self.assertEqual(r["statuses"], ["ok"])
        alpha = {pt["n"]: pt["alpha"] for pt in r["systematics"]["n_scan"]["points"]}
        self.assertGreater(abs(alpha[50.0] - alpha[20.0]), 1e-3, alpha)  # n = 50 is fitted at 50, not at the bound 20

    def test_unconverged_and_degenerate_fits_fail_at_every_setting(self):
        for gof_p_min in (0.05, 0.5):
            for rel in (0.5, 0.1):
                for edm in (1e-5, 1e-6):
                    th = {"gof_p_min": gof_p_min, "tail_rel_unc_max": rel}
                    with self.subTest(case="one-call limit", gof=gof_p_min, rel=rel, edm=edm):
                        r = cr.shape_fit(spec(self.cb, "cb_low", thresholds=th,
                                              minimizer={"edm_tol": edm, "max_calls": 1}))
                        self.assertIn("fit_failed", r["statuses"])
                        self.assertNotIn("ok", r["statuses"])
                        self.assertIsNone(r["parameters"])
                        self.assertIn("call_limit", r["minimizer"]["reasons"])
                    with self.subTest(case="fully correlated", gof=gof_p_min, rel=rel, edm=edm):
                        r = cr.shape_fit(spec(self.gauss, "gauss", thresholds=th, minimizer={"edm_tol": edm}),
                                         model_hook=DegenerateWidth())
                        self.assertIn("fit_failed", r["statuses"])
                        self.assertNotIn("ok", r["statuses"])
                        self.assertIsNone(r["parameters"])
                        self.assertEqual(r["minimizer"]["covariance"], "not positive definite")
        # the positive control of the same machinery: the plain Gaussian passes
        r = cr.shape_fit(spec(self.gauss, "gauss"))
        self.assertEqual(r["statuses"], ["ok"])


class Floors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = random.Random(13)
        signal = [rng.gauss(0.0, 1.0) for _ in range(5000)]
        cls.sample_values = signal + [rng.uniform(-6.0, 6.0) for _ in range(2000)]
        cls.control_sample = [rng.uniform(-6.0, 6.0) for _ in range(4000)]
        cls.sloped = [-6.0 + 12.0 * math.sqrt(rng.random()) for _ in range(4000)]
        cls.wide = signal + [rng.uniform(-20.0, 20.0) for _ in range(6000)]
        cls.wide_sloped = signal + [-20.0 + 40.0 * math.sqrt(rng.random()) for _ in range(6000)]
        cls.sparse = signal + [rng.uniform(-6.0, 6.0) for _ in range(2000)] + [rng.uniform(30.0, 40.0) for _ in range(10)]
        late = []
        for _ in range(8000):
            late.append(-abs(rng.gauss(0.0, 2.0)) if rng.random() < 0.4 else rng.expovariate(0.1))
        cls.late = late + [rng.uniform(-20.0, 80.0) for _ in range(1000)]

    def control(self, **kw):
        block = {"source": "control", "control": {"values": self.control_sample}, "range": [-6.0, 6.0], "scale_factor": 0.5,
                 "scale_factor_unc": 0.0, "outside_fitted_distribution": True, "kind": "shifted-timing"}
        block.update(kw)
        return block

    def fit(self, sample_values, floor, model="gauss_plus_const", **kw):
        s = spec(sample_values, model, fit_range=kw.pop("fit_range", [-6.0, 6.0]), **kw)
        if floor is not None:
            s["floor"] = floor
        r = cr.shape_fit(s)
        check_ok_rule(self, r["statuses"])
        return set(r["statuses"]), r

    def test_floor_from_a_qualifying_control(self):
        st, r = self.fit(self.sample_values, self.control())
        self.assertFalse(st & {"floor_from_tails", "floor_from_sideband", "insufficient_entries"}, st)
        self.assertAlmostEqual(r["floor"]["floor_given"], 0.5 * 4000 / 12.0, places=9)
        st, _ = self.fit(self.sample_values, self.control(use={"constraint_sigma": 1.0}))
        self.assertFalse(st & {"floor_from_tails", "floor_from_sideband", "insufficient_entries"}, st)
        self.assertEqual(len(r["floor"]["delta_core_sigma_from_floor_unc"]), 2)

    def test_floor_not_from_a_qualifying_control(self):
        cases = {
            "free": None,
            "looser than the control": self.control(use={"constraint_sigma": 100.0}),
            "sloped control": self.control(control={"values": self.sloped}),
            "unequal noise rate": self.control(kind="other-channels", noise_rate_control=1.0, noise_rate_fit=2.0,
                                               noise_rate_control_unc=0.1, noise_rate_fit_unc=0.1),
            "inside the fitted distribution": self.control(outside_fitted_distribution=False),
        }
        for name, floor in cases.items():
            with self.subTest(case=name):
                st, _ = self.fit(self.sample_values, floor)
                self.assertIn("floor_from_tails", st)
        with self.subTest(case="10-entry control"):
            st, _ = self.fit(self.sample_values, self.control(control={"values": self.control_sample[:10]}, scale_factor=200.0))
            self.assertTrue({"floor_from_tails", "insufficient_entries"} <= st, st)

    def sideband(self, **kw):
        block = {"source": "sideband", "range": [8.0, 20.0], "range_fixed_before_fit": True,
                 "flatness_argument": "random coincidences, uniform in time by construction",
                 "signal_tail_estimate": 0.01, "signal_tail_source": "simulation"}
        block.update(kw)
        return block

    def test_sideband(self):
        st, _ = self.fit(self.wide, self.sideband())
        self.assertIn("floor_from_sideband", st)
        self.assertNotIn("floor_from_tails", st)
        cases = {"range changed after the fit": (self.wide, self.sideband(range_fixed_before_fit=False)),
                 "sloped": (self.wide_sloped, self.sideband()),
                 "signal tail above the statistical uncertainty": (self.wide, self.sideband(signal_tail_estimate=500.0)),
                 "signal tail fitted to the same sample": (self.wide, self.sideband(signal_tail_source="same-sample"))}
        for name, (sample_values, floor) in cases.items():
            with self.subTest(case=name):
                st, _ = self.fit(sample_values, floor)
                self.assertIn("floor_from_tails", st)
                self.assertNotIn("floor_from_sideband", st)
        with self.subTest(case="10-entry sideband"):
            st, _ = self.fit(self.sparse, self.sideband(range=[30.0, 40.0]))
            self.assertTrue({"floor_from_tails", "insufficient_entries"} <= st, st)

    def rate(self, **kw):
        block = {"source": "random_hit_rate", "rate": 10.0, "rate_unc": 0.5, "entries": 1000,
                 "sample": "signal-free-outside", "factor_to_c_r": 1.0}
        block.update(kw)
        return block

    def test_late_tail_floor(self):
        kw = {"model": "gauss_late_tail_const", "fit_range": [-20.0, 80.0], "g_late": {"kind": "exponential"}}
        st, r = self.fit(self.late, self.rate(), **kw)
        self.assertFalse(st & {"floor_from_tails", "floor_from_sideband", "insufficient_entries", "fit_failed"}, st)
        self.assertEqual(r["units"]["c_r"], "sum of weights per GeV")
        for name, floor in {"free": None, "rate from the fitted sample": self.rate(sample="fitted-sample"),
                            "rate used more loosely": self.rate(use={"constraint_sigma": 5.0})}.items():
            with self.subTest(case=name):
                st, _ = self.fit(self.late, floor, **kw)
                self.assertIn("floor_from_tails", st)
        st, _ = self.fit(self.late, self.rate(entries=10), **kw)
        self.assertTrue({"floor_from_tails", "insufficient_entries"} <= st, st)


class InputsSettingsAndCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = random.Random(12)
        cls.cb = cb_draws(rng, 10000, 1.5, 5.0)
        rng = random.Random(15)
        cls.mirror = cb_draws(rng, 10000, 1.5, 5.0, mirror=True)

    def test_threshold_and_setting_limits_refused(self):
        bad = [{"thresholds": {"gof_p_min": 0.01}}, {"thresholds": {"gof_p_min": 1.0}},
               {"thresholds": {"tail_rel_unc_max": 0.6}}, {"thresholds": {"n_max": 60}},
               {"thresholds": {"min_entries": 50}}, {"thresholds": {"min_tail_entries": 5}},
               {"thresholds": {"k_tail": 4}}, {"minimizer": {"edm_tol": 1e-4}}, {"gof": {"statistic": "chi2"}},
               {"gof": {"min_bin_entries": 2}}, {"gof": {"bin_width": 10.0}}, {"bounds": {"alpha": [-2.0, 5.0]}},
               {"fixed": {"alpha": -1.0}}, {"model": "landau"}, {"typo": 1}, {"n_grid": [2, 3, 5]}]
        for extra in bad:
            with self.subTest(extra=extra):
                with self.assertRaises(cr.ShapeInputError):
                    cr.shape_fit(dict(spec(self.cb[:500], "cb_low"), **extra))
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "bad.json"
            path.write_text(json.dumps(dict(spec(self.cb[:500], "cb_low"), thresholds={"n_max": 60})))
            proc = run_cli("--shape-fit", path)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)["error_kind"], "invalid-input")
        self.assertEqual(json.loads(proc.stdout)["status"], "rejected")

    def test_non_default_values_reported(self):
        r = cr.shape_fit(spec(self.cb, "cb_low", fixed={"n": 5.0}, thresholds={"gof_p_min": 0.1, "k_tail": 2.0},
                              minimizer={"edm_tol": 1e-6}))
        self.assertEqual(r["non_default_settings"], {"gof_p_min": 0.1, "k_tail": 2.0, "minimizer.edm_tol": 1e-6})
        self.assertEqual(r["thresholds"]["min_entries"], 100.0)

    def test_weights_enter_as_effective_entries(self):
        plain = cr.shape_fit(spec(self.cb, "cb_low", fixed={"n": 5.0}))
        doubled = cr.shape_fit({"unit": "GeV", "sample": {"values": self.cb, "weights": [2.0] * len(self.cb)},
                                "model": "cb_low", "fixed": {"n": 5.0}, "bootstrap": {"replicas": 0}})
        self.assertAlmostEqual(doubled["input"]["effective_entries"], len(self.cb), places=6)
        self.assertAlmostEqual(doubled["input"]["sum_w"], 2.0 * len(self.cb), places=6)
        for key in ("sigma", "alpha", "mu"):
            self.assertAlmostEqual(doubled["parameters"][key]["value"], plain["parameters"][key]["value"], delta=1e-6)
            self.assertAlmostEqual(doubled["parameters"][key]["uncertainty"], plain["parameters"][key]["uncertainty"],
                                   delta=1e-6)
        self.assertAlmostEqual(doubled["parameters"]["N_s"]["value"] / plain["parameters"]["N_s"]["value"], 2.0,
                               delta=1e-6)

    def test_units_echoed_and_high_side_mirror(self):
        r = cr.shape_fit(spec(self.mirror, "cb_high", fixed={"n": 5.0},
                              fixed_sources={"n": {"source": "generated value", "uncertainty": 0.0}}))
        self.assertEqual(r["tail_sides"], ["high"])
        alpha = r["parameters"]["alpha"]
        self.assertGreater(alpha["value"], 0)
        self.assertLess(abs(alpha["value"] - 1.5) / alpha["uncertainty"], 3.0)
        self.assertEqual(r["units"], {"N_s": "sum of weights", "mu": "GeV", "sigma": "GeV", "alpha": "sigma", "n": "1"})
        self.assertEqual(r["statuses"], ["ok"])
        self.assertGreater(r["tails"]["high"]["join"], r["parameters"]["mu"]["value"])

    def test_histogram_input(self):
        edges = [-10.0 + 0.25 * i for i in range(65)]
        counts = [0] * 64
        for x in self.cb:
            k = int((x + 10.0) // 0.25)
            if 0 <= k < 64:
                counts[k] += 1
        r = cr.shape_fit({"unit": "GeV", "histogram": {"edges": edges, "counts": counts}, "model": "cb_low",
                          "fixed": {"n": 5.0}, "fixed_sources": {"n": {"source": "generated", "uncertainty": 0.0}},
                          "bootstrap": {"replicas": 3, "seed": 1}})
        self.assertEqual(r["statuses"], ["ok"])
        self.assertIsNotNone(r["effective_sigma"]["central"]["bootstrap_uncertainty"])
        coarse = {"unit": "GeV", "histogram": {"edges": [-10.0 + 2.0 * i for i in range(9)],
                                               "counts": [sum(counts[8 * i:8 * i + 8]) for i in range(8)]},
                  "model": "gauss"}
        with self.assertRaises(cr.ShapeInputError):
            cr.shape_fit(coarse)

    def test_cli_example_missing_and_malformed(self):
        proc = run_cli("--shape-fit", ASSET)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["status_label"], "synthetic")
        self.assertEqual(out["statuses"], ["ok"])
        self.assertIn("n_scan", out["systematics"])
        with tempfile.TemporaryDirectory() as scratch:
            proc = run_cli("--shape-fit", Path(scratch) / "missing.json")
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(json.loads(proc.stdout)["error_kind"], "invalid-input")
            bad = Path(scratch) / "bad.json"
            bad.write_text("{not json")
            proc = run_cli("--shape-fit", bad)
            self.assertEqual(proc.returncode, 1)
            self.assertIs(json.loads(proc.stdout)["ok"], False)
        proc = run_cli("--shape-fit", ASSET, "--fit", ASSET)
        self.assertEqual(proc.returncode, 2)

    def test_fit_and_evaluate_unchanged_from_the_stage_base(self):
        recorded = {  # SHA-256 of stdout from the stage-base script, cd482753352f
            ("--fit", "calorimeter-response.example.json"):
                "0679684abc264425207ec69e4d1d5d6e86b70b3a69c89749894670c39cca5898",
            ("--evaluate", "--stochastic", "0.10", "--noise", "0.20", "--constant", "0.007", "--energy", "100"):
                "679df3f046296de189d36f6b95f67659cbdea0c04abfcf11ca645f88411d7e6a",
            ("--evaluate", "--stochastic", "0.1", "--energy", "10"):
                "33db564668523b3f520fbe62ca47b282df5061575d063f4d4d4e170875eb5db4",
        }
        for args, digest in recorded.items():
            with self.subTest(args=args):
                argv = [str(SCRIPT.parent.parent / "assets" / a) if a.endswith(".json") else a for a in args]
                proc = subprocess.run([sys.executable, "-B", str(SCRIPT), *argv], capture_output=True, text=True,
                                      timeout=TIMEOUT, cwd=str(ROOT))
                self.assertEqual(hashlib.sha256(proc.stdout.encode()).hexdigest(), digest)


# ---------------------------------------------------------------- the input-label rule (bin/LABEL-RULE.md items 1-6)
def _strict(text):
    """Strict JSON: NaN and Infinity are refused."""
    def bad(token):
        raise ValueError(f"non-strict JSON constant {token}")
    return json.loads(text, parse_constant=bad)


class InputLabelRule(unittest.TestCase):
    """--shape-fit labels: sticky labels (failed, unvalidated, preliminary, synthetic, asimov, user-supplied) carried
    from the input's status / status_label / status_labels and a SYNTHETIC: or ASIMOV: note prefix; --status added,
    never replacing; an upgrading --status (observed, validated-in-scope) on a sticky input refused (exit 2); the
    input's own non-sticky label never adopted; run-status tokens through core.status.artifact_labels; rejections as
    strict JSON with status rejected and the labels so far. The expected labels are the rule's, written here; the
    negative control is the unlabelled input with --status observed, which must not be refused. Seed 21 (a pure
    Gaussian fitted with gauss, which passes)."""

    @classmethod
    def setUpClass(cls):
        rng = random.Random(21)
        cls.base = {"unit": "GeV", "sample": {"values": [round(rng.gauss(0.0, 1.0), 6) for _ in range(2000)]},
                    "model": "gauss", "bootstrap": {"replicas": 0}}

    def run_spec(self, extra, *args, drop=()):
        """Run --shape-fit in an empty working directory; returns (exit, stdout JSON, files left in the directory)."""
        doc = dict(self.base, **extra)
        for key in drop:
            doc.pop(key, None)
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "in" / "spec.json"
            path.parent.mkdir()
            path.write_text(json.dumps(doc))
            work = Path(scratch) / "work"
            work.mkdir()
            proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "--shape-fit", str(path), *args],
                                  capture_output=True, text=True, timeout=TIMEOUT, cwd=str(work))
            written = sorted(p.name for p in work.iterdir()) + sorted(p.name for p in path.parent.iterdir()
                                                                       if p.name != "spec.json")
        self.assertNotIn("Traceback", proc.stderr)
        return proc.returncode, _strict(proc.stdout), written

    def assert_labels(self, out, labels, first):
        self.assertEqual(out["status_labels"], labels)
        self.assertEqual(out["status_label"], first)
        self.assertIs(out["not_observed"], bool({"synthetic", "asimov"} & set(labels)))

    def assert_rejected(self, code, out, written, labels):
        self.assertEqual(code, 2)
        self.assertEqual(out["status"], "rejected")
        self.assertIs(out["ok"], False)
        self.assertTrue(out["error"])
        self.assertEqual(out["status_labels"], labels)
        self.assertEqual(written, [])

    def test_shipped_synthetic_example_stays_synthetic(self):
        proc = run_cli("--shape-fit", ASSET)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = _strict(proc.stdout)
        self.assertEqual(out["status"], "ok")
        self.assert_labels(out, ["synthetic"], "synthetic")

    def test_synthetic_input_is_synthetic(self):
        code, out, written = self.run_spec({"status": "synthetic"})
        self.assertEqual((code, out["status"], written), (0, "ok", []))
        self.assert_labels(out, ["synthetic"], "synthetic")

    def test_status_unvalidated_keeps_synthetic(self):
        code, out, _ = self.run_spec({"status": "synthetic"}, "--status", "unvalidated")
        self.assertEqual(code, 0)
        self.assert_labels(out, ["synthetic", "unvalidated"], "synthetic")

    def test_upgrading_status_on_synthetic_input_rejected(self):
        for value in ("observed", "validated-in-scope"):
            for flag in ("--status", "--stat"):  # an abbreviation counts as given
                with self.subTest(value=value, flag=flag):
                    code, out, written = self.run_spec({"status": "synthetic"}, flag, value)
                    self.assert_rejected(code, out, written, ["synthetic"])
                    self.assertNotIn(value, out["status_labels"])
        proc = run_cli("--shape-fit", ASSET, "--status", "observed")  # the audit's reproduction (R/1)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(_strict(proc.stdout)["status_labels"], ["synthetic"])

    def test_synthetic_note_prefix_is_carried(self):
        for note, label in (("SYNTHETIC: toy draws", "synthetic"), ("ASIMOV dataset", "asimov")):
            with self.subTest(note=note):
                code, out, _ = self.run_spec({"note": note})
                self.assertEqual(code, 0)
                self.assert_labels(out, [label], label)
                code, out, written = self.run_spec({"note": note}, "--status", "observed")
                self.assert_rejected(code, out, written, [label])
        code, out, _ = self.run_spec({"note": "a note about synthetic data"})  # not the first word
        self.assert_labels(out, ["unvalidated"], "unvalidated")

    def test_observed_labelled_input_not_adopted(self):
        for value in ("observed", "validated-in-scope", "projection"):
            with self.subTest(value=value):
                code, out, _ = self.run_spec({"status": value})
                self.assertEqual(code, 0)
                self.assert_labels(out, ["unvalidated"], "unvalidated")
                code, out, _ = self.run_spec({"status_label": value})
                self.assert_labels(out, ["unvalidated"], "unvalidated")

    def test_negative_control_unlabelled_input_with_status_observed(self):
        code, out, written = self.run_spec({}, "--status", "observed")
        self.assertEqual((code, out["status"], written), (0, "ok", []))
        self.assert_labels(out, ["observed"], "observed")
        code, out, _ = self.run_spec({})
        self.assert_labels(out, ["unvalidated"], "unvalidated")

    def test_run_status_ok_carries_nothing(self):
        for value in ("ok", "passed", "converged"):
            with self.subTest(value=value):
                code, out, _ = self.run_spec({"status": value})
                self.assertEqual(code, 0)
                self.assert_labels(out, ["unvalidated"], "unvalidated")
                code, out, _ = self.run_spec({"status": value}, "--status", "observed")
                self.assertEqual(code, 0)
                self.assert_labels(out, ["observed"], "observed")

    def test_run_status_fail_carries_failed(self):
        for value in ("fail", "failed", "not-converged"):
            with self.subTest(value=value):
                code, out, _ = self.run_spec({"status": value})
                self.assertEqual(code, 0)  # the run itself passes; the input's failure is carried
                self.assert_labels(out, ["failed"], "failed")
                code, out, written = self.run_spec({"status": value}, "--status", "observed")
                self.assert_rejected(code, out, written, ["failed"])
        code, out, _ = self.run_spec({"status": "incomplete"})
        self.assert_labels(out, ["unvalidated"], "unvalidated")

    def test_run_status_without_artifact_rejected(self):
        for value in ("rejected", "error", "refused", "not-run", "missing-dependency"):
            with self.subTest(value=value):
                code, out, written = self.run_spec({"status": value})
                self.assert_rejected(code, out, written, ["unvalidated"])

    def test_unknown_status_rejected(self):
        code, out, written = self.run_spec({"status": "bogus"})
        self.assert_rejected(code, out, written, ["unvalidated"])
        code, out, written = self.run_spec({"status": "synthetic, bogus"})  # the labels found so far
        self.assert_rejected(code, out, written, ["synthetic"])

    def test_status_label_ok_rejected(self):
        for key in ("status_label", "status_labels"):
            with self.subTest(key=key):
                code, out, written = self.run_spec({key: "ok"})
                self.assert_rejected(code, out, written, ["unvalidated"])

    def test_non_string_label_rejected(self):
        for extra in ({"status": 1}, {"status_label": None}, {"status_labels": ["synthetic", 2]}):
            with self.subTest(extra=extra):
                code, out, written = self.run_spec(extra)
                self.assertEqual((code, out["status"], written), (2, "rejected", []))

    def test_two_label_input_carries_both(self):
        for extra in ({"status": "synthetic, asimov"}, {"status": ["asimov", "synthetic"]},
                      {"status_labels": "Synthetic;ASIMOV"}, {"Status_Label": "asimov", "STATUS": "synthetic"},
                      {"status_label": "preliminary", "status_labels": ["synthetic", "asimov"]}):
            with self.subTest(extra=extra):
                code, out, _ = self.run_spec(extra)
                self.assertEqual(code, 0)
                self.assertIn("synthetic", out["status_labels"])
                self.assertIn("asimov", out["status_labels"])
                self.assertEqual(out["status_label"], "synthetic")
                self.assertIs(out["not_observed"], True)

    def test_status_projection_with_and_without_sticky_input(self):
        code, out, _ = self.run_spec({"status": "synthetic"}, "--status", "projection")
        self.assertEqual(code, 0)
        self.assert_labels(out, ["synthetic", "projection"], "synthetic")
        code, out, _ = self.run_spec({}, "--status", "projection")
        self.assertEqual(code, 0)
        self.assert_labels(out, ["projection"], "projection")
        for value in ("failed", "preliminary", "asimov", "user-supplied", "outside-validated-range"):
            with self.subTest(value=value):
                code, out, _ = self.run_spec({"status": "synthetic"}, "--status", value)
                self.assertEqual(code, 0)
                self.assertEqual(out["status_labels"], ["synthetic", value])

    def test_failed_fit_adds_failed_and_keeps_the_input_label(self):
        code, out, written = self.run_spec({"status": "synthetic", "model": "cb_low"})
        self.assertEqual((code, out["status"], written), (1, "failed", []))
        self.assert_labels(out, ["synthetic", "failed"], "failed")

    def test_specification_rejection_reports_the_labels(self):
        code, out, written = self.run_spec({"status": "synthetic", "typo": 1})
        self.assert_rejected(code, out, written, ["synthetic"])
        code, out, written = self.run_spec({"status": "synthetic", "thresholds": {"n_max": 60}}, "--status",
                                           "projection")
        self.assert_rejected(code, out, written, ["synthetic", "projection"])


class ContractOutputs(unittest.TestCase):
    """G-LBL-MINOR item 2: the contract (contracts/tool_contracts/calorimeter_resolution.json) lists status and method
    as outputs of every mode, and its summary names the --shape-fit outputs status_label, status_labels,
    not_observed and ok, with status the run status there. Checked on the shipped synthetic example; negative
    control: --fit and --evaluate do not write the label outputs, so the summary's per-mode split is needed."""

    LABEL_OUTPUTS = ("status_label", "status_labels", "not_observed", "ok")

    def setUp(self):
        self.contract = json.loads((ROOT / "contracts" / "tool_contracts" / "calorimeter_resolution.json").read_text(
            encoding="utf-8"))
        self.op = self.contract["operations"][0]

    def test_shape_fit_writes_the_outputs_the_contract_names(self):
        p = run_cli("--shape-fit", ASSET)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        for o in self.op["outputs"]:
            self.assertIn(o["name"], out)
        for name in self.LABEL_OUTPUTS:
            self.assertIn(name, self.op["summary"])
            self.assertIn(name, out)
        self.assertIn(out["status"], ("ok", "failed", "rejected"))  # a run status, not a label
        self.assertEqual((out["status_label"], out["status_labels"], out["not_observed"]),
                         ("synthetic", ["synthetic"], True))
        self.assertIn("run status (ok, failed, rejected) for --shape-fit", self.op["summary"])

    def test_negative_control_fit_and_evaluate_write_no_label_outputs(self):
        for args in (["--fit", ROOT / "skills" / "hep-detector" / "assets" / "calorimeter-response.example.json"],
                     ["--evaluate", "--stochastic", "0.1", "--noise", "0.2", "--constant", "0.007"]):
            with self.subTest(mode=args[0]):
                p = run_cli(*args)
                self.assertEqual(p.returncode, 0, p.stderr)
                out = json.loads(p.stdout)
                for o in self.op["outputs"]:
                    self.assertIn(o["name"], out)
                self.assertFalse(set(self.LABEL_OUTPUTS[:3]) & set(out), sorted(out))


if __name__ == "__main__":
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    unittest.main()
