"""skills/hep-statistics/scripts/state_space.py (hep-statistics DOM-3): oracles, negative benchmarks, the applicability
conditions and the propagation of the ledger (spec Part B section 6.8 DOM-3, section 7.1).

Four-part set (spec Part B section 7.1):
- oracle (acceptance: agreement with the analytic local-level model): the steady-state predicted variance
  P = (q + sqrt(q^2 + 4 q)) / 2 sigma^2, the gain P / (P + sigma^2), the interior smoothed variance
  sigma^2 sqrt(q / (q + 4)) and the two-sided exponential smoothing weights of a long local-level series; the zero-noise
  limit against change_point.weighted_fit (constant and linear) and the infinite-noise limit (the data themselves);
  the likelihood and the smoothed signal of every component against an independent dense computation (the restricted
  likelihood of y = X delta + u and universal kriging, NumPy); the OU component against build_covariance.py's exp-time
  covariance, the OU recursion against periodicity_scan.py's surrogate, the local-level limit of OU; the Ljung-Box test
  against modulation_series_fit.py's residual_acf; a per-period phi series (27-day Bartels times) smoothed;
- coverage: the smoothed interval of the state with known variances in seeded toys (small N, fast tier; not the
  acceptance), and the preregistered study docs/dev/hep-statistics-plan/studies/DOM-3/ (development record; source
  repository only) for estimated variances and the size of the zero-variance test, run as batch jobs;
- negative benchmarks: unordered times and malformed inputs rejected; correlated errors and low counts refused; a test
  without toys incomplete; the toy cap not lifted; a non-white residual warned, and failed under a strict threshold
  declared in advance; a zero variance on its bound found exactly, accepted through boundary_minimum and warned;
- label and ledger: the ledger reaches result_artifact.py and the publication gate; the contract equals the
  generated table and passes tool_contract.check; --help runs without NumPy.
All inputs SYNTHETIC.
"""
import contextlib
import importlib.util
import io
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402
from core.stats import change_point  # noqa: E402

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:  # pragma: no cover
    np = None
    HAVE_NUMPY = False
try:
    import scipy  # noqa: F401
    HAVE_SCIPY = HAVE_NUMPY
except ImportError:  # pragma: no cover
    HAVE_SCIPY = False

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/state_space.py"


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"dom3_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TOOL = load_script("state_space")


def run(cfg, *argv, command="smooth", appl=None):
    """(exit code, stdout JSON) of one in-process run."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "in.json"
        p.write_text(json.dumps(cfg))
        args = [command, "--input", str(p), *argv]
        if appl is not None:
            (Path(td) / "appl.json").write_text(json.dumps(appl))
            args += ["--applicability", str(Path(td) / "appl.json")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                code = TOOL.main(args)
            except SystemExit as exc:  # argparse errors
                code = exc.code
        return code, json.loads(buf.getvalue())


def items(out):
    return {i["name"]: i for i in out.get("assumption_ledger", [])}


def series(n, q, sigma=1.0, seed=1, level0=3.0):
    """A local-level series: random walk of variance q per step plus N(0, sigma^2)."""
    rng = random.Random(seed)
    x, out = level0, []
    for _ in range(n):
        out.append(x + rng.gauss(0.0, sigma))
        x += rng.gauss(0.0, math.sqrt(q))
    return out


def smoothed(model_spec, hp, t, y, h, initial="diffuse"):
    m = TOOL.Model(model_spec, initial)
    kf = TOOL.kalman(m, hp, t, y, h, keep=True)
    means, covs = TOOL.smooth(m, kf)
    sig = [sum(m.z[k] * x[k] for k in range(m.m)) for x in means]
    sd = [math.sqrt(sum(m.z[a] * m.z[b] * c[a][b] for a in range(m.m) for b in range(m.m))) for c in covs]
    return m, kf, means, covs, sig, sd


class AnalyticLocalLevel(unittest.TestCase):
    """Acceptance: the analytic local-level model (q = sigma_eta^2 / sigma_eps^2, unit steps, constant sigma)."""

    N = 401

    def setUp(self):
        self.t = [float(i) for i in range(self.N)]
        self.h = [1.0] * self.N

    def test_steady_state_variance_gain_and_smoothed_variance(self):
        for q in (0.01, 0.1, 1.0, 4.0, 25.0):
            _m, kf, _means, covs, _sig, _sd = smoothed({"level": {"variance": q}}, {"level_variance": q}, self.t,
                                                       [0.0] * self.N, self.h)
            pbar = (q + math.sqrt(q * q + 4.0 * q)) / 2.0
            mid = kf["steps"][self.N // 2]
            self.assertAlmostEqual(mid["P"][0][0], pbar, delta=1e-12 * max(1.0, pbar))
            self.assertAlmostEqual(mid["K"][0], pbar / (pbar + 1.0), delta=1e-12)
            self.assertAlmostEqual(covs[self.N // 2][0][0], math.sqrt(q / (q + 4.0)), delta=1e-12)

    def test_two_sided_exponential_smoothing_weights(self):
        """Interior smoothing weights of the local level: w_j = (1 - theta) / (1 + theta) theta^|j|, theta = 1 - K."""
        for q in (0.1, 1.0):
            c = self.N // 2
            y = [1.0 if i == c else 0.0 for i in range(self.N)]
            _m, _kf, _means, _covs, sig, _sd = smoothed({"level": {"variance": q}}, {"level_variance": q}, self.t,
                                                        y, self.h)
            pbar = (q + math.sqrt(q * q + 4.0 * q)) / 2.0
            theta = 1.0 - pbar / (pbar + 1.0)
            for j in (-5, -1, 0, 1, 2, 7):
                w = (1.0 - theta) / (1.0 + theta) * theta ** abs(j)
                self.assertAlmostEqual(sig[c + j], w, delta=1e-12)

    def test_zero_noise_limit_is_the_weighted_fit(self):
        rng = random.Random(4)
        n = 30
        t = sorted(rng.uniform(0, 50) for _ in range(n))
        e = [rng.uniform(0.5, 2.0) for _ in range(n)]
        y = [2.0 + 0.1 * ti + rng.gauss(0, s) for ti, s in zip(t, e)]
        h = [s * s for s in e]
        ref = change_point.weighted_fit(t, y, e, "constant")
        _m, _kf, _means, _covs, sig, sd = smoothed({"level": {"variance": 0.0}}, {"level_variance": 0.0}, t, y, h)
        for v, s in zip(sig, sd):
            self.assertAlmostEqual(v, ref["params"]["mean"], delta=1e-11)
            self.assertAlmostEqual(s, ref["params"]["mean_error"], delta=1e-12)
        lin = change_point.weighted_fit(t, y, e, "linear")
        _m, _kf, means, _covs, sig, _sd = smoothed({"slope": {"variance": 0.0}},
                                                    {"level_variance": 0.0, "slope_variance": 0.0}, t, y, h)
        for ti, v, x in zip(t, sig, means):
            self.assertAlmostEqual(v, lin["params"]["intercept"] + lin["params"]["slope"] * ti, delta=1e-9)
            self.assertAlmostEqual(x[1], lin["params"]["slope"], delta=1e-11)

    def test_infinite_noise_limit_is_the_data(self):
        y = series(40, 1.0)
        h = [0.25] * 40
        _m, _kf, _means, _covs, sig, sd = smoothed({"level": {"variance": 1e12}}, {"level_variance": 1e12},
                                                   self.t[:40], y, h)
        for a, b in zip(sig, y):
            self.assertAlmostEqual(a, b, delta=1e-9)
        for s in sd:
            self.assertAlmostEqual(s, 0.5, delta=1e-9)

    def test_cli_reports_the_analytic_smoothed_standard_deviation(self):
        q = 1.0
        y = series(self.N, q, seed=7)
        code, out = run({"values": y, "errors": [1.0] * self.N, "model": {"level": {"variance": q}}})
        self.assertEqual(code, 0, out)
        sd = out["smoothed"]["level"]["sd"][self.N // 2]
        self.assertAlmostEqual(sd, math.sqrt(math.sqrt(q / (q + 4.0))), delta=1e-12)
        iv = out["smoothed"]["level"]["intervals"]["0.682689"]
        mid = out["smoothed"]["level"]["mean"][self.N // 2]
        self.assertAlmostEqual(iv["upper"][self.N // 2] - mid, sd, delta=1e-12)
        self.assertEqual(out["zero_noise_reference"]["model"], "constant")


@unittest.skipUnless(HAVE_NUMPY, "the dense oracle needs NumPy")
class DenseOracle(unittest.TestCase):
    """Restricted likelihood of y = X delta + u, Cov(u) = V + D, and universal kriging of the signal, computed densely
    (written here independently of the filter)."""

    def setUp(self):
        rng = random.Random(5)
        self.t = [0.0]
        for _ in range(39):
            self.t.append(self.t[-1] + rng.uniform(0.5, 1.5))
        self.h = [rng.uniform(0.25, 2.25) for _ in self.t]
        self.rng = rng

    def dense(self, model, hp, y, initial):
        t = np.array(self.t)
        n = len(t)
        cols, v = [], np.zeros((n, n))
        dd = t - t[0]
        if model.has_level:
            cols.append(np.ones(n))
            v += hp.get("level_variance", 0.0) * np.minimum.outer(dd, dd)
            if model.has_slope:
                cols.append(dd)
                lo, hi = np.minimum.outer(dd, dd), np.maximum.outer(dd, dd)
                v += hp["slope_variance"] * lo * lo * (3 * hi - lo) / 6.0
        if model.cycle == "ou":
            v += hp["ou_variance"] * np.exp(-np.abs(np.subtract.outer(t, t)) / hp["ou_tau"])
        if model.cycle == "ar1":
            k = np.arange(n)
            v += hp["ar1_variance"] * hp["ar1_phi"] ** np.abs(np.subtract.outer(k, k))
        s = v + np.diag(np.array(self.h) + hp.get("irregular_variance", 0.0))
        si = np.linalg.inv(s)
        yv = np.array(y)
        if cols:
            x = np.array(cols).T
            xsx = x.T @ si @ x
            b = np.linalg.solve(xsx, x.T @ si @ yv)
            r = yv - x @ b
            d = x.shape[1]
            extra = np.linalg.slogdet(xsx)[1] if initial == "diffuse" else 0.0
            nll = 0.5 * ((n - (d if initial == "diffuse" else 0)) * math.log(2 * math.pi) + np.linalg.slogdet(s)[1]
                         + extra + r @ si @ r)
            mean = x @ b + v @ si @ r
            g = x - v @ si @ x
            cov = v - v @ si @ v + g @ np.linalg.inv(xsx) @ g.T
        else:
            nll = 0.5 * (n * math.log(2 * math.pi) + np.linalg.slogdet(s)[1] + yv @ si @ yv)
            mean, cov = v @ si @ yv, v - v @ si @ v
        return nll, mean, np.sqrt(np.diag(cov))

    CASES = [({"level": {"variance": 0.3}}, {"level_variance": 0.3}),
             ({"slope": {"variance": 0.05}, "level": {"variance": 0.2}}, {"level_variance": 0.2, "slope_variance": 0.05}),
             ({"level": {"variance": 0.3}, "ou": {"tau": 3.0, "variance": 2.0}},
              {"level_variance": 0.3, "ou_variance": 2.0, "ou_tau": 3.0}),
             ({"ar1": {"phi": 0.6, "variance": 2.0}, "irregular": {"variance": 0.4}},
              {"ar1_variance": 2.0, "ar1_phi": 0.6, "irregular_variance": 0.4}),
             ({"level": {"variance": 0.0}, "irregular": {"variance": 0.1}}, {"level_variance": 0.0, "irregular_variance": 0.1})]

    def test_likelihood_and_smoothed_signal(self):
        for spec, hp in self.CASES:
            for initial in ("diffuse", "fixed"):
                with self.subTest(spec=list(spec), initial=initial):
                    m = TOOL.Model(spec, initial)
                    y = TOOL.simulate(m, dict(hp), self.t, self.h, self.rng, delta=[5.0, 0.2][:m.d])
                    _m, kf, _means, _covs, sig, sd = smoothed(spec, hp, self.t, y, self.h, initial)
                    nll, mean, sds = self.dense(m, hp, y, initial)
                    self.assertAlmostEqual(kf["nll"], nll, delta=1e-9 * max(1.0, abs(nll)))
                    self.assertLess(max(abs(a - b) for a, b in zip(sig, mean)), 1e-8)
                    self.assertLess(max(abs(a - b) for a, b in zip(sd, sds)), 1e-8)
                    fast = TOOL.kalman(m, hp, self.t, y, self.h)
                    self.assertAlmostEqual(fast["nll"], kf["nll"], delta=1e-10 * max(1.0, abs(nll)))


@unittest.skipUnless(HAVE_NUMPY, "build_covariance.py and periodicity_scan.py need NumPy")
class ReusedModels(unittest.TestCase):
    """The OU component is build_covariance.py's exp-time kernel and periodicity_scan.py's OU surrogate; the OU model
    with tau -> infinity at fixed 2 s2 / tau is the local level."""

    def test_ornstein_uhlenbeck_likelihood_equals_the_exp_time_covariance(self):
        bc = load_script("build_covariance")
        t = [0.0, 1.0, 2.5, 4.0, 4.5, 7.0, 9.0, 9.5, 12.0, 15.0]
        e = [0.5, 0.7, 0.6, 0.9, 0.5, 0.8, 0.6, 0.7, 0.5, 0.6]
        s, tau = 1.3, 2.7
        res = bc.build({"times": t, "sources": [{"name": "stat", "model": "none", "sigma": e},
                                                {"name": "tdep", "model": "exp-time", "tau": tau,
                                                 "sigma": [s] * len(t)}]})
        cov = np.array(res["total"])
        y = np.array([0.3, -0.2, 0.5, 1.1, 0.9, -0.4, 0.2, 0.0, -0.7, 0.4])
        nll_dense = 0.5 * (len(t) * math.log(2 * math.pi) + np.linalg.slogdet(cov)[1] + y @ np.linalg.solve(cov, y))
        m = TOOL.Model({"ou": {"tau": tau, "variance": s * s}})
        kf = TOOL.kalman(m, {"ou_variance": s * s, "ou_tau": tau}, t, list(y), [x * x for x in e])
        self.assertAlmostEqual(kf["nll"], nll_dense, delta=1e-10)

    def test_ornstein_uhlenbeck_and_autoregressive_recursions_are_periodicity_scans(self):
        ps = load_script("periodicity_scan")
        t = np.array([0.0, 1.0, 2.5, 4.0, 4.5, 7.0])
        z = np.array([0.3, -1.2, 0.5, 2.0, -0.4, 0.8])

        class FixedNormals:
            def normal(self, loc, scale, size=None):
                return z.copy() if size is not None else float(loc + scale * z[0])

        for kind, model in (("ou", {"kind": "ou", "mean": 0.0, "tau": 2.0, "variance": 1.7}),
                            ("ar1", {"kind": "ar1", "mean": 0.0, "phi": 0.6, "variance": 1.7})):
            x = ps._surrogate(np, FixedNormals(), t, np.ones(len(t)), model)
            m = TOOL.Model({kind: {"tau" if kind == "ou" else "phi": model.get("tau", model.get("phi")),
                                 "variance": 1.7}})
            hp = dict(m.fixed)
            for i in range(1, len(t)):
                tm, qm = m.transition(hp, float(t[i] - t[i - 1]))
                self.assertAlmostEqual(x[i] - tm[0][0] * x[i - 1], math.sqrt(qm[0][0]) * z[i], delta=1e-12)

    def test_ornstein_uhlenbeck_with_long_time_constant_is_the_local_level(self):
        y = series(50, 0.5, seed=3)
        t = [float(i) for i in range(50)]
        h = [1.0] * 50
        q, tau = 0.5, 1e7
        _m, _kf, _means, _covs, sig_l, sd_l = smoothed({"level": {"variance": q}}, {"level_variance": q}, t, y, h)
        _m, _kf, _means, _covs, sig_o, sd_o = smoothed({"ou": {"tau": tau, "variance": q * tau / 2.0}},
                                                       {"ou_variance": q * tau / 2.0, "ou_tau": tau}, t, y, h)
        self.assertLess(max(abs(a - b) for a, b in zip(sig_l, sig_o)), 1e-4)
        self.assertLess(max(abs(a - b) for a, b in zip(sd_l, sd_o)), 1e-4)

    @unittest.skipUnless(HAVE_SCIPY, "modulation_series_fit.py needs SciPy")
    def test_ljung_box_is_modulation_series_fits(self):
        msf = load_script("modulation_series_fit")
        resid = series(37, 0.0, seed=9, level0=0.0)
        stub = SimpleNamespace(m=SimpleNamespace(series=[SimpleNamespace(name="s", n_periods=37, n_bins=1)]),
                               ys=[np.array(resid)], L=[np.eye(37)])
        ref = msf.SeriesFit.residual_acf(stub, [np.zeros(37)]) if hasattr(msf, "SeriesFit") else None
        if ref is None:
            cls = next(c for c in vars(msf).values() if isinstance(c, type) and hasattr(c, "residual_acf"))
            ref = cls.residual_acf(stub, [np.zeros(37)])
        mine = TOOL.ljung_box(resid)
        self.assertAlmostEqual(mine["ljung_box_q"], ref["s"]["ljung_box_q"], delta=1e-10)
        self.assertEqual(mine["lags"], ref["s"]["ljung_box_lags"])
        self.assertAlmostEqual(mine["p_value"], ref["s"]["ljung_box_p"], delta=1e-10)


class PerPeriodPhiSeries(unittest.TestCase):
    """Validation on a per-period phi series (spec DOM-3): modulation potentials in GV on 27-day Bartels rotations,
    drifting as a random walk, with per-period errors; the smoother recovers the drift within its intervals and the
    innovations are white."""

    def test_local_level_on_a_phi_series(self):
        rng = random.Random(27)
        n, q_true, err = 80, 0.0004, 0.02     # GV^2 per 27 days, GV
        t = [27.0 * (2400 + k) for k in range(n)]
        phi, truth, vals = 0.55, [], []
        for _ in range(n):
            truth.append(phi)
            vals.append(phi + rng.gauss(0.0, err))
            phi += rng.gauss(0.0, math.sqrt(q_true * 27.0 / 27.0))
        code, out = run({"times": t, "values": vals, "errors": [err] * n, "model": {"level": {"variance": "free"}}},
                        "--cl", "0.95")
        self.assertEqual(code, 0, out)
        est = out["hyperparameters"]["level_variance"]["estimate"] * 27.0
        self.assertTrue(0.2 * q_true < est < 5.0 * q_true, est)
        iv = out["smoothed"]["level"]["intervals"]["0.95"]
        inside = sum(lo <= x <= hi for lo, hi, x in zip(iv["lower"], iv["upper"], truth))
        self.assertGreaterEqual(inside, 0.8 * n)
        self.assertGreater(out["whiteness"]["p_value"], 0.01)
        self.assertEqual(len(out["innovations"]), n - 1)


class Coverage(unittest.TestCase):
    """Fast tier (not the acceptance): with known variances the smoothed 68.27% interval of the state at the middle of
    the series covers the truth at the nominal rate; 400 seeded toys, |coverage - 0.6827| <= 4 binomial errors."""

    def test_known_variance_smoothed_interval(self):
        n, q, toys = 41, 0.5, 400
        t = [float(i) for i in range(n)]
        h = [1.0] * n
        m = TOOL.Model({"level": {"variance": q}})
        hp = {"level_variance": q}
        covered = 0
        for i in range(toys):
            rng = random.Random(9_000 + i)
            x, ys, truth = 0.0, [], []
            for _ in range(n):
                truth.append(x)
                ys.append(x + rng.gauss(0.0, 1.0))
                x += rng.gauss(0.0, math.sqrt(q))
            kf = TOOL.kalman(m, hp, t, ys, h, keep=True)
            means, covs = TOOL.smooth(m, kf)
            c = n // 2
            covered += abs(means[c][0] - truth[c]) <= math.sqrt(covs[c][0][0])
        nominal = 0.682689492137086
        self.assertLessEqual(abs(covered / toys - nominal), 4.0 * math.sqrt(nominal * (1 - nominal) / toys))


class Negatives(unittest.TestCase):
    BASE = {"values": series(30, 0.2), "errors": [1.0] * 30, "model": {"level": {"variance": "free"}}}

    def cfg(self, **kw):
        c = json.loads(json.dumps(self.BASE))
        c.update(kw)
        return c

    def test_unordered_times_rejected(self):
        t = list(range(30))
        t[3], t[4] = t[4], t[3]
        code, out = run(self.cfg(times=t))
        self.assertEqual(code, 2, out)
        self.assertIn("times-ordered", out["error"])

    def test_malformed_inputs(self):
        bad = [{"values": [1, 2, 3, 4, 5, 6]},
               self.cfg(model={"level": {"variance": "free"}, "trend": {}}),
               self.cfg(model={"ar1": {"phi": 0.5, "variance": 1}, "ou": {"tau": 1, "variance": 1}}),
               self.cfg(model={"ar1": {"phi": 1.2, "variance": 1}}),
               self.cfg(model={"ou": {"variance": 1}}),
               self.cfg(model={"level": {"variance": -1}}),
               self.cfg(model={"irregular": {"variance": 1}}),
               self.cfg(errors=[1.0] * 29 + [0.0]),
               self.cfg(values=[1.0, 2.0, 3.0], errors=[1.0] * 3),
               self.cfg(extra=1),
               self.cfg(initial="exact")]
        for cfg in bad:
            with self.subTest(cfg=str(cfg)[:80]):
                code, out = run(cfg)
                self.assertEqual(code, 2, out)
                self.assertEqual(out["status"], "rejected")

    def test_correlated_errors_refused(self):
        n = 30
        cov = [[1.0 if i == j else 0.3 for j in range(n)] for i in range(n)]
        code, out = run(self.cfg(covariance=cov, errors=[1.0] * n))
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(items(out)["measurement-errors-independent"]["result"], "fail")
        diag = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
        code, out = run(self.cfg(covariance=diag, errors=[1.0] * n))
        self.assertEqual(code, 0, out)
        self.assertEqual(items(out)["measurement-errors-independent"]["result"], "pass")

    def test_low_counts_refused_high_counts_pass(self):
        code, out = run(self.cfg(counts=[5] * 30))
        self.assertEqual(code, 1, out)
        self.assertIn("non-Gaussian", items(out)["gaussian-measurement-errors"]["note"])
        code, out = run(self.cfg(counts=[400] * 30))
        self.assertEqual(code, 0, out)
        self.assertEqual(items(out)["gaussian-measurement-errors"]["result"], "pass")
        code, out = run(self.cfg())
        self.assertEqual(items(out)["gaussian-measurement-errors"]["result"], "not-checked")

    def test_test_without_toys_is_incomplete(self):
        code, out = run(self.cfg(), "--component", "level", command="test")
        self.assertEqual(code, 3, out)
        it = items(out)["boundary-null-calibrated"]
        self.assertEqual((it["result"], it["action"]), ("fail", "none"))
        self.assertIsNone(out["p_value"])
        self.assertIsNone(out["chibar_reference"]["p_value"])

    def test_test_needs_a_free_variance_and_a_seed_and_respects_the_toy_cap(self):
        code, out = run(self.cfg(model={"level": {"variance": 0.1}}), "--component", "level", "--toys", "5",
                        "--seed", "1", command="test")
        self.assertEqual(code, 2, out)
        code, out = run(self.cfg(), "--component", "level", "--toys", "5", command="test")
        self.assertEqual(code, 2, out)
        code, out = run(self.cfg(), "--component", "level", "--toys", "20000", "--seed", "1",
                        "--allow-outside-validated-range", command="test")
        self.assertEqual(code, 2, out)
        self.assertIn("not lifted", out["error"])

    def test_non_white_residuals_warn_and_fail_only_under_a_declared_strict_threshold(self):
        rng = random.Random(2)
        n, c, vals = 120, 0.0, []
        for _ in range(n):       # strong AR(1) noise fitted as a level with a fixed, too small variance
            c = 0.95 * c + rng.gauss(0.0, 1.0)
            vals.append(c)
        cfg = {"values": vals, "errors": [0.3] * n, "model": {"level": {"variance": 0.0}}}
        code, out = run(cfg)
        self.assertEqual(code, 0, out)
        it = items(out)["residual-whiteness"]
        self.assertEqual((it["result"], it["action"]), ("fail", "warned"))
        self.assertLess(it["evidence"]["value"]["p_value"], 0.01)
        self.assertEqual(items(out)["residual-whiteness-strict"]["result"], "pass")
        appl = {"overrides": [{"condition": "residual-whiteness-strict", "value": 0.001,
                               "justification": "strict threshold declared before the fit (test)"}]}
        code, out = run(cfg, appl=appl)
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(items(out)["residual-whiteness-strict"]["override"]["value"], 0.001)

    def test_zero_variance_on_its_bound(self):
        y = series(60, 0.0, seed=12)
        code, out = run({"values": y, "errors": [1.0] * 60, "model": {"level": {"variance": "free"}}})
        self.assertEqual(code, 0, out)
        hp = out["hyperparameters"]["level_variance"]
        if hp["at_bound"]:
            self.assertEqual(hp["estimate"], 0.0)
            led = items(out)
            self.assertEqual(led["boundary-minimum"]["result"], "pass")
            self.assertTrue(led["boundary-minimum"].get("summary"))
            self.assertEqual(led["variance-on-boundary"]["action"], "warned")
            ref = out["zero_noise_reference"]["params"]
            self.assertAlmostEqual(out["smoothed"]["level"]["mean"][0], ref["mean"], delta=1e-10)
        else:
            self.fail(f"seed 12 was chosen with the estimate on the bound: {hp}")


class ZeroVarianceTest(unittest.TestCase):
    def test_random_walk_is_detected_and_reproducible(self):
        cfg = {"values": series(50, 0.5, seed=3), "errors": [1.0] * 50, "model": {"level": {"variance": "free"}}}
        code, out = run(cfg, "--component", "level", "--toys", "19", "--seed", "5", command="test")
        self.assertEqual(code, 0, out)
        self.assertGreater(out["statistic"], 10.0)
        self.assertAlmostEqual(out["p_value"], 1.0 / 20.0)
        it = items(out)["boundary-null-calibrated"]
        self.assertEqual((it["result"], it["action"], it["method_switched_to"]),
                         ("fail", "method-switched", "toy-calibrated p-value"))
        self.assertEqual(items(out)["ensemble-consistency"]["result"], "pass")
        self.assertIsNone(out["chibar_reference"]["p_value"])
        code2, out2 = run(cfg, "--component", "level", "--toys", "19", "--seed", "5", command="test")
        self.assertEqual(out2["p_value"], out["p_value"])
        self.assertEqual(out2["pile_up_fraction"], out["pile_up_fraction"])

    def test_estimate_at_zero_gives_p_one(self):
        cfg = {"values": series(60, 0.0, seed=12), "errors": [1.0] * 60, "model": {"level": {"variance": "free"}}}
        code, out = run(cfg, "--component", "level", "--toys", "9", "--seed", "2", command="test")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["statistic"], 0.0)
        self.assertTrue(out["estimate_at_zero"])
        self.assertEqual(out["p_value"], 1.0)

    def test_stationary_component_with_fixed_dynamics_reports_the_chibar_reference_unused(self):
        rng = random.Random(8)
        n, c, vals = 60, 0.0, []
        for _ in range(n):
            c = 0.5 * c + rng.gauss(0.0, math.sqrt(1.0 - 0.25))
            vals.append(c + rng.gauss(0.0, 0.5))
        cfg = {"values": vals, "errors": [0.5] * n, "model": {"ar1": {"phi": 0.5, "variance": "free"}}}
        code, out = run(cfg, "--component", "ar1", "--toys", "9", "--seed", "4", command="test")
        self.assertEqual(code, 0, out)
        ref = out["chibar_reference"]
        self.assertFalse(ref["used"])
        self.assertIsNotNone(ref["p_value"])
        cfg["model"] = {"ar1": {"phi": "free", "variance": "free"}}
        code, out = run(cfg, "--component", "ar1", "--toys", "5", "--seed", "4", command="test")
        self.assertEqual(code, 0, out)
        self.assertIsNone(out["chibar_reference"]["p_value"])
        self.assertIn("Davies", out["chibar_reference"]["note"])


# A white-noise series (T = 100, unit errors; item 1416 of the DOM-3 study, rounded to 1e-12) whose restricted
# likelihood in q has a local minimum at q = 0.059 (NLL 161.664) and the global one at q = 7.0e-4 (NLL 161.485), with
# NLL(0) = 161.563: with the two starts of the first release both fits reached the local minimum, the zero candidate
# won, its boundary check failed and the fit failed (step-8 review, should-fix 2).
BIMODAL = [
    0.163131880293, -2.309024143666, -0.766122182774, -1.058595781775, 2.056728661343, 0.820317409,
    1.073372337325, 0.422129640586, -1.552365355284, 0.672362488067, 0.711096867947, -0.178713050876,
    -0.826530653701, -0.83220794952, 1.565291350734, 0.966408827172, 1.06718306335, 0.002239888386,
    0.643217806708, -0.720170810169, 0.207259325236, 0.659893072577, -0.006005053049, -2.149641744157,
    -1.663943508392, -0.672469815408, -4.006965425398, -1.047817589618, -0.525348120141, -0.254876296534,
    0.382770437207, -0.161594281873, 0.420345126205, 0.954472670931, 2.214504897056, 1.814130939026,
    1.761088176918, -0.905101814076, 2.898716580422, 0.054159447879, 0.469214187966, 0.146030822299,
    -0.213106205282, -0.303637150432, 0.520377868987, -1.465713917556, -0.082119352179, 0.012117336129,
    -1.787942611259, -0.343336310745, 0.339705982472, 0.648902199517, 1.091956354303, 0.383769350615,
    0.210045847025, 2.320317227686, 0.300410041229, -1.409086321492, 0.53292931873, 1.168825832475,
    1.249435841732, 0.23384604212, 0.74626442604, -0.964298649762, 0.372176164963, -1.305792110123,
    0.423924346843, 0.445122452134, 1.078992167574, 1.107654772421, 0.358783323004, 0.929525787731,
    2.537502760274, -0.279572794957, -1.13748557417, 0.567596348077, 1.732945185884, -3.313612953633,
    2.048062262, -0.793371424114, -1.060943874427, 0.931596166952, 0.279215950059, 0.87882489239,
    0.470454268518, -0.372003450111, -0.084553820062, -0.869409974482, -0.12449082021, -0.001067461102,
    2.042208509255, 0.626026277707, 0.701068211993, -1.902265108386, 0.29821584736, 0.654884019663,
    1.111620207421, -0.026967028969, 0.03229714381, 0.626482852999,
]


class FailurePaths(unittest.TestCase):
    """fit-converged, boundary-minimum and toy-fits-converged fail the run (exit 1, status failed), with their ledger
    result and action (step-8 review, blocking 1); a failed test run carries no p-value (should-fix 3); the
    near-bound start and the restart after a failed boundary check find the global minimum (should-fix 2)."""

    def cfg(self):
        return {"values": series(40, 0.3, seed=21), "errors": [1.0] * 40, "model": {"level": {"variance": "free"}}}

    def patched(self, name, value):
        old = getattr(TOOL, name)
        setattr(TOOL, name, value)
        self.addCleanup(setattr, TOOL, name, old)
        return old

    def test_fit_not_converged_fails(self):
        self.patched("fit", lambda *a, **k: {"ok": False, "reasons": ["no-candidate-converged"],
                                             "log": TOOL._import("core.stats.fit_diagnostics").FitLog(), "scale": 1.0})
        code, out = run(self.cfg())
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        it = items(out)["fit-converged"]
        self.assertEqual((it["result"], it["action"]), ("fail", "none"))
        code, out = run(self.cfg(), "--component", "level", "--toys", "5", "--seed", "1", command="test")
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        it = items(out)["fit-converged"]
        self.assertEqual((it["result"], it["action"]), ("fail", "none"))
        self.assertNotIn("p_value", out)

    def test_boundary_not_a_minimum_fails(self):
        y = series(60, 0.0, seed=12)          # its estimate lies on the bound (test_zero_variance_on_its_bound)
        self.patched("_boundary_check", lambda *a, **k: {"ok": False, "regime": "not-a-minimum",
                                                         "parameters": ["level_variance"]})
        code, out = run({"values": y, "errors": [1.0] * 60, "model": {"level": {"variance": "free"}}})
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        led = items(out)
        self.assertEqual((led["boundary-minimum"]["result"], led["boundary-minimum"]["action"]), ("fail", "none"))
        self.assertEqual(led["fit-converged"]["result"], "fail")

    def test_failed_toy_fits_fail_the_test_and_null_the_p_value(self):
        real = TOOL.lr_statistic
        calls = {"n": 0}

        def flaky(*a, **k):
            calls["n"] += 1
            r = real(*a, **k)
            if calls["n"] > 1 and calls["n"] % 3 == 0:     # every third toy fit fails: far above the 1% share
                return {"ok": False, "f0": r["f0"], "f1": r["f1"]}
            return r
        self.patched("lr_statistic", flaky)
        code, out = run(self.cfg(), "--component", "level", "--toys", "9", "--seed", "3", command="test")
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        it = items(out)["toy-fits-converged"]
        self.assertEqual((it["result"], it["action"]), ("fail", "none"))
        self.assertEqual(out["failed_toys"], 3)
        self.assertIsNone(out["p_value"])
        self.assertIsNotNone(out["p_value_not_a_result"])

    def test_bimodal_likelihood_reaches_the_global_minimum(self):
        t, h = [float(i) for i in range(100)], [1.0] * 100
        m = TOOL.Model({"level": {"variance": "free"}})
        fr = TOOL.fit(m, t, BIMODAL, h)
        self.assertTrue(fr["ok"], fr.get("reasons"))
        self.assertAlmostEqual(fr["hp"]["level_variance"], 6.965e-4, delta=2e-6)
        self.assertAlmostEqual(fr["nll"], 161.48511, delta=1e-4)
        self.assertLess(fr["nll"], TOOL.kalman(m, {"level_variance": 0.0}, t, BIMODAL, h)["nll"])
        r = TOOL.lr_statistic(m, t, BIMODAL, h, "level")
        self.assertTrue(r["ok"])
        self.assertAlmostEqual(r["lr"], 0.15576, delta=1e-4)
        # the restart alone (with the first release's two starts) also finds it
        self.patched("FIRST_STARTS", (math.log(0.1), 0.0))
        fr2 = TOOL.fit(m, t, BIMODAL, h)
        self.assertTrue(fr2["ok"] and fr2["restarted"], fr2.get("reasons"))
        self.assertAlmostEqual(fr2["hp"]["level_variance"], fr["hp"]["level_variance"], delta=1e-7)

    def test_dynamics_of_a_zero_variance_component_are_not_identified(self):
        y = series(60, 0.0, seed=12)
        code, out = run({"values": y, "errors": [1.0] * 60,
                         "model": {"level": {"variance": 0.0}, "ar1": {"variance": 0.0, "phi": "free"}}})
        self.assertEqual(code, 0, out)
        ph = out["hyperparameters"]["ar1_phi"]
        self.assertIsNone(ph["estimate"])
        self.assertFalse(ph["identified"])


class LabelsAndLedger(unittest.TestCase):
    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        cfg = {"values": series(40, 0.3), "errors": [1.0] * 40, "model": {"level": {"variance": "free"}}}
        code, out = run(cfg, "--status", "synthetic")
        self.assertEqual(code, 0, out)
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="profile-likelihood-wilks", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (DOM-3 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["synthetic"], backend=None,
                            poi=["level_variance"], model=None, prior=None, sampler=None, assume_status=None,
                            artifact_id="dom3-ledger", objective="DOM-3", created="2026-12-16")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        gate = publication_gate(art)
        summary = {i["name"]: i for i in gate["ledger_summary"]}
        self.assertEqual(summary["hyperparameters-known"]["action"], "warned")
        self.assertEqual(gate["status"], "failed")   # the synthetic label fails the gate; the ledger is listed anyway

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "state_space.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), ["smooth", "test"])
        for op in contract["operations"]:
            self.assertEqual(op["applicability"], table[op["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])

    def test_help_without_numpy(self):
        for command in ("smooth", "test"):
            p = subprocess.run([sys.executable, "-B", "-c", "import sys; sys.modules['numpy'] = None; "
                                "sys.modules['scipy'] = None; import runpy; "
                                f"sys.argv = ['m', {command!r}, '--help']; "
                                f"runpy.run_path({str(SCRIPTS / 'state_space.py')!r}, run_name='__main__')"],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("--input", p.stdout)

    def test_runs_without_numpy(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "in.json"
            p.write_text(json.dumps({"values": series(20, 0.3), "errors": [1.0] * 20,
                                     "model": {"level": {"variance": "free"}}}))
            r = subprocess.run([sys.executable, "-B", "-c", "import sys; sys.modules['numpy'] = None; "
                                "import runpy; sys.argv = ['m', 'smooth', '--input', sys.argv[1]]; "
                                f"runpy.run_path({str(SCRIPTS / 'state_space.py')!r}, run_name='__main__')", str(p)],
                               capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"], "ok")


if __name__ == "__main__":
    unittest.main()
