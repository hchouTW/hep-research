"""Parameters keep their meaning whatever the order of the table (core/stats/model_spec.py from_document).

An implementation reads theta in its own order. A document may list the same names in another order (its parameter
table, or a card without a table, whose order is the poi first and then first use); theta was handed over by position,
so the values were exchanged with no error.

Oracles: SciPy and NumPy densities and predictions written out here for one named point (line and broken power law:
GLS chi2; on/off, template and shape counts: Poisson and normal log densities; EFT: the quadratic form by hand; Hessian
set: the penalized chi2 by hand; amplitude and decay time: |a|^2 over a Monte Carlo sum and a quadrature), and closed
forms: the GLS solution of a line, and the exact template yields A = 22, B = 20 of 0.5 A + 0.8 B = 27, 0.5 A + 0.2 B = 15.
Tolerance, fixed before the first run: 1e-8 relative to max(1, |-ln L|); fitted values 1e-4. All inputs SYNTHETIC."""
import importlib
import itertools
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in ("examples/stats-benchmarks/coverage-grid", "skills/hep-statistics/scripts", "."):
    sys.path.insert(0, str(ROOT / _p))
sys.dont_write_bytecode = True

from core.stats import eft_quadratic, model_adapters  # noqa: E402,F401
from core.stats import intervals  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402

try:
    import numpy as np
    from scipy import integrate, stats
except ImportError:
    np = None

X, Y = [0.0, 1.0, 2.0, 3.0, 4.0], [1.1, 2.9, 5.2, 7.1, 8.8]


def spec(kind, ref, family, names, point, provenance=None):
    return {"schema": "model-spec/1", "parameters": [{"name": n, "role": "poi", "init": point[n]} for n in names],
            "nll": {"family": family, "implementation": {"kind": kind, "ref": ref}, "constants": "theta-free-dropped"},
            "metadata": {"provenance": provenance or {}}}


def orders(names):
    return list(itertools.permutations(names))


def line_case():
    cov = np.diag([0.04] * 5) + 0.01
    r = np.array(Y) - (1.0 + 2.0 * np.array(X))
    return {"a": 1.0, "b": 2.0}, 0.5 * float(r @ np.linalg.solve(cov, r)), {"x": X, "y": Y, "cov": cov.tolist()}


def power_law_case():
    point = {"log_a": 1.0, "gamma1": 2.0, "gamma2": 3.0, "log_xb": math.log(4.0)}
    x = [1.0, 2.0, 4.0, 8.0, 16.0]
    pred = [math.exp(1.0 - (2.0 if v < 4 else 3.0) * math.log(v / 4.0)) for v in x]
    y = [p * (1 + e) for p, e in zip(pred, (0.02, -0.03, 0.01, 0.02, -0.01))]
    want = 0.5 * sum(((a - p) / (0.03 * p)) ** 2 for a, p in zip(y, pred))
    return point, want, {"x": x, "y": y, "cov": np.diag([(0.03 * p) ** 2 for p in pred]).tolist()}


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class TableInAnotherOrder(unittest.TestCase):
    def check(self, build, point, want, dataset, base_dir=None):
        for names in orders(point):
            with self.subTest(order=names):
                m = ms.from_document(build(names), dataset=dataset, base_dir=base_dir)
                self.assertEqual(m.names, names)
                self.assertAlmostEqual(m.nll(point), want, delta=1e-8 * max(1.0, abs(want)))
                self.assertAlmostEqual(m.nll([point[n] for n in names]), want, delta=1e-8 * max(1.0, abs(want)))

    def test_builtin_gaussian_chi2(self):
        for family, (point, want, dataset) in (("line", line_case()), ("broken-power-law", power_law_case())):
            self.check(lambda names, f=family, p=point: spec("builtin", f"gaussian-chi2/{f}", "gaussian-chi2", names, p),
                       point, want, dataset)

    def test_covariance_fit(self):
        importlib.import_module("covariance_fit")
        for family, (point, want, dataset) in (("line", line_case()), ("broken-power-law", power_law_case())):
            self.check(lambda names, f=family, p=point: spec("adapter", "covariance-fit", "gaussian-chi2", names, p,
                                                             {"covariance_fit_model": f}), point, want, dataset)

    def test_line_fit_gives_the_closed_form_solution(self):
        point, _, dataset = line_case()
        a = np.c_[np.ones(5), X]
        w = np.linalg.inv(np.array(dataset["cov"]))
        best = np.linalg.solve(a.T @ w @ a, a.T @ w @ np.array(Y))
        for names in orders(point):
            m = ms.from_document(spec("builtin", "gaussian-chi2/line", "gaussian-chi2", names, point), dataset=dataset)
            fit = dict(zip(m.names, intervals.Problem(m, "b").fit().x))
            self.assertAlmostEqual(fit["a"], best[0], delta=1e-4)
            self.assertAlmostEqual(fit["b"], best[1], delta=1e-4)

    def test_counting_on_off(self):
        mod = importlib.import_module("run")
        mod.register_model_spec_adapter()
        want = 7.0 - 9 * math.log(7.0) + 0.5 * ((5.2 - 5.0) / 0.5) ** 2
        self.check(lambda names: spec("adapter", "counting-on-off", "binned-poisson", names, {"s": 2.0, "b": 5.0},
                                      {"sigma_b": 0.5}), {"s": 2.0, "b": 5.0}, want, {"observed": [9], "aux": [5.2]})

    def test_eft_quadratic(self):
        form = {"b": [50.0, 20.0], "I": [[5.0, 1.0], [-2.0, 3.0]],
                "Q": [[[1.0, 2.0], [0.5, 0.0]], [[0.5, 0.0], [3.0, 1.0]]]}
        nu = [50.0 + 5.0 + 1.0 + 1.0 - 0.5 + 0.75, 20.0 + 1.0 - 1.5 + 2.0 + 0.25]    # at cHW = 1, cHB = -0.5
        want = sum(v - n * math.log(v) for v, n in zip(nu, (58, 21)))
        point = {"cHW": 1.0, "cHB": -0.5}

        def build(names):
            doc = eft_quadratic.model_spec_document(form, ["cHW", "cHB"])
            doc["parameters"] = sorted(doc["parameters"], key=lambda r: names.index(r["name"]))
            return doc
        self.check(build, point, want, {"observed": [58, 21]})
        # a document written before the names were stored is read by position, as when it was written
        old = eft_quadratic.model_spec_document(form, ["c2", "c1"])
        old["metadata"]["provenance"]["eft_quadratic"].pop("names", None)
        m = ms.from_document(old, dataset={"observed": [58, 21]})
        self.assertAlmostEqual(m.nll({"c2": 1.0, "c1": -0.5}), want, delta=1e-8 * abs(want))

    def test_hessian_profiling(self):
        hp = importlib.import_module("hessian_profiling")
        cov, y = np.diag([1.0, 1.0, 4.0]), [11.0, 20.0, 33.0]
        src = {"error_type": "hessian", "covariance": cov.tolist(), "tolerance_delta_chi2": 1.0, "data": y,
               "members": [[10.0, 20.0, 30.0], [11.0, 20.5, 30.0], [9.0, 19.5, 30.0], [10.0, 21.0, 32.0], [10.0, 19.0, 28.0]]}
        r = np.array([10.0, 20.0, 30.0]) + np.array([1.0, 0.5, 0.0]) + 0.2 * np.array([0.0, 1.0, 2.0]) - np.array(y)
        want = 0.5 * float(r @ np.linalg.solve(cov, r) + 1.0 + 0.04)

        def build(names):
            doc = hp.model_spec_document(src)
            doc["parameters"] = sorted(doc["parameters"], key=lambda q: names.index(q["name"]))
            return doc
        self.check(build, {"w1": 1.0, "w2": 0.2}, want, {"data": y})

    def test_amplitude_and_decay_time(self):
        aa = importlib.import_module("amplitude_and_angular")
        aa.register_model_spec_adapters()
        g = np.random.default_rng(1)
        d = g.normal(size=(6, 2)) + 1j * g.normal(size=(6, 2))
        mc = g.normal(size=(50, 2)) + 1j * g.normal(size=(50, 2))
        blocks = {"data_re": d.real.ravel().tolist(), "data_im": d.imag.ravel().tolist(), "mc_re": mc.real.ravel().tolist(),
                  "mc_im": mc.imag.ravel().tolist(), "mc_w": [1.0] * 50, "w": [1.0] * 6}
        shapes = {"data_re": [6, 2], "data_im": [6, 2], "mc_re": [50, 2], "mc_im": [50, 2], "mc_w": [50], "w": [6]}
        c = 0.8 - 0.3j
        want = float(-np.log(np.abs(d[:, 0] + c * d[:, 1]) ** 2).sum()
                     + 6 * math.log(float(np.mean(np.abs(mc[:, 0] + c * mc[:, 1]) ** 2))))

        def reordered(kind, parts, names):
            doc = aa.model_spec_document(kind, parts)
            doc.pop("_blocks")
            doc["parameters"] = sorted(doc["parameters"], key=lambda q: names.index(q["name"]))
            return doc
        self.check(lambda names: reordered("amplitude-fit", {"components": ["f0", "rho"], "shapes": shapes,
                                                             "blocks": blocks}, names),
                   {"re_rho": 0.8, "im_rho": -0.3}, want, blocks)
        t, q = [0.5, 1.2, 2.0, 3.3], [1, -1, 1, -1]
        norm = integrate.quad(lambda z: math.exp(-z / 1.5), 0, 20)[0]
        want = -sum(math.log(0.5 * math.exp(-a / 1.5) * (1 + s * 0.6 * (-0.1 * math.cos(0.5 * a) - 0.7 * math.sin(0.5 * a)))
                             / norm) for a, s in zip(t, q))
        model = {"range": [0.0, 20.0], "physics": {"tau": 1.5, "dgamma": 0.0, "dm": 0.5, "S": 0.7, "C": -0.1, "A_dg": 0.0},
                 "free": ["S", "C"], "resolution": {"sigma_t": 0.0, "bias": 0.0}, "acceptance": None,
                 "calibration": {"p": [0.2], "eta_ref": 0.0}}
        dataset = {"t": t, "tag": q, "w": [1.0] * 4}
        self.check(lambda names: reordered("time-fit", {"model": model, "blocks": dataset}, names),
                   {"S": 0.7, "C": -0.1}, want, dataset)

    def test_modulation_series(self):
        """The closure at its truth has -ln L = 0 (dataset equal to the prediction, nuisances 0), in any table order."""
        import copy
        msf = importlib.import_module("tests.skills.hep_statistics.test_modulation_series_fit")
        cfg, truth = msf.base_config(4)
        cfg, params = msf.with_truth_values(cfg, truth)
        cfg["status"], start = "synthetic", cfg.pop("start")
        cfg["series"][0]["measurement"]["status"] = ["synthetic"]
        cfg["closure"] = {"truth": {k: v for k, v in params.items() if not k.startswith("p_time")}, "tau_corr_days": 27.0,
                          "n": 5, "seed": 5, "first": 0, "start": start}
        m = msf.tool.closure_model_spec(copy.deepcopy(cfg), msf.PLUGIN)
        point = {p.name: p.init for p in m.parameters}
        rows = [{k: v for k, v in {"name": p.name, "role": p.role, "init": p.init, "lower": p.lower, "upper": p.upper}.items()
                 if v is not None} for p in m.parameters]
        for step in (1, 2):
            doc = copy.deepcopy(m.doc)
            doc["parameters"] = rows[::-1] if step == 1 else rows[1::2] + rows[::2]
            got = ms.from_document(doc, base_dir=msf.PLUGIN)
            self.assertAlmostEqual(got.nll(point), 0.0, delta=1e-8)

    def test_toys_follow_the_names(self):
        point, _, dataset = line_case()
        toys = []
        for names in orders(point):
            m = ms.from_document(spec("builtin", "gaussian-chi2/line", "gaussian-chi2", names, point), dataset=dataset)
            toy = m.toy_generator("plug-in", point)(random.Random(3), 0)
            self.assertEqual(dict(zip(m.names, toy.theta_gen)), point)
            toys.append(toy.main["y"])
        self.assertEqual(toys[0], toys[1])
        self.assertLess(max(abs(y - 1.0 - 2.0 * x) for x, y in zip(X, toys[0])), 6 * math.sqrt(0.05))

    def test_other_names_keep_their_positions(self):
        """Names that are not the implementation's own cannot be matched: the table is read in the documented order."""
        point, want, dataset = line_case()
        m = ms.from_document(spec("builtin", "gaussian-chi2/line", "gaussian-chi2", ("offset", "slope"),
                                  {"offset": 1.0, "slope": 2.0}), dataset=dataset)
        self.assertAlmostEqual(m.nll({"offset": 1.0, "slope": 2.0}), want, delta=1e-8 * max(1.0, want))


def count_card(ref, signal_first, constrained):
    def con(p, hi, lo):
        return [{"type": "constrained-normalization", "parameter": p, "hi": hi, "lo": lo}] if constrained else []
    free = [] if constrained else [{"type": "free-normalization", "parameter": "B"}]
    samples = [{"name": "s", "channel": "c", "yields": [5.0, 8.0] if constrained else [0.5, 0.5],
                "modifiers": [{"type": "poi", "parameter": "A"}] + con("alpha", 1.1, 0.9)},
               {"name": "b", "channel": "c", "yields": [20.0, 10.0] if constrained else [0.8, 0.2],
                "modifiers": free + con("beta", 1.2, 0.8)}]
    return {"poi": "A", "ensemble": "plug-in", "channels": [{"name": "c", "role": "signal-region", "observed": [27, 15]}],
            "samples": samples if signal_first else samples[::-1],
            "constraints": [{"parameter": p, "kind": "auxiliary-measurement", "aux_id": p, "form": "gaussian"}
                            for p in ("alpha", "beta")] if constrained else [],
            "nll": {"family": "binned-poisson", "constants": "theta-free-dropped",
                    "implementation": {"kind": "adapter", "ref": ref}}}


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class CardWithoutATable(unittest.TestCase):
    def test_template_fit_yields(self):
        for signal_first in (True, False):
            with self.subTest(signal_first=signal_first):
                m = ms.from_document(count_card("template-fit", signal_first, False))
                fit = dict(zip(m.names, intervals.Problem(m).fit().x))
                self.assertAlmostEqual(fit["A"], 22.0, delta=1e-3)
                self.assertAlmostEqual(fit["B"], 20.0, delta=1e-3)
                toy = m.toy_generator("plug-in", {"A": 4000.0, "B": 90000.0})(random.Random(1), 0)
                self.assertEqual(dict(zip(m.names, toy.theta_gen)), {"A": 4000.0, "B": 90000.0})
                self.assertLess(abs(toy.main["observed"][0] - 74000.0), 6 * math.sqrt(74000.0))

    def test_best_fits_against_the_sympy_solutions(self):
        """Oracle (symbolic): SymPy solves the likelihood equations in exact rationals, for the yields of a two-bin
        template fit (sympy.stats' Poisson densities) and for a line with correlated Gaussian errors (the density of
        sympy.stats' multivariate normal). The fits return the solutions under the right names in every order of the
        samples and of the table (1e-3 and 1e-4); negative control: the exchanged values are not the solution."""
        try:
            import sympy as sp
            from sympy.stats import MultivariateNormal, Poisson, density
        except ImportError:
            self.skipTest("SymPy is not installed")
        A, B, rate = sp.symbols("A B rate", positive=True)
        nus = [A / 2 + 4 * B / 5, A / 2 + B / 5]
        scores = [sp.diff(-sp.expand_log(sp.log(density(Poisson("N", rate))(n)), force=True), rate).subs(rate, nu) * nu
                  for n, nu in zip((27, 15), nus)]
        (found,) = sp.solve(scores, (A, B), dict=True)
        self.assertNotEqual(found[A], found[B])
        for signal_first in (True, False):
            m = ms.from_document(count_card("template-fit", signal_first, False))
            fit = dict(zip(m.names, intervals.Problem(m).fit().x))
            with self.subTest(signal_first=signal_first):
                self.assertAlmostEqual(fit["A"], float(found[A]), delta=1e-3)
                self.assertAlmostEqual(fit["B"], float(found[B]), delta=1e-3)
        a, b = sp.symbols("a b", real=True)
        cov = sp.eye(5) / 25 + sp.ones(5, 5) / 100
        mean = [a + b * int(x) for x in X]
        measured = [sp.Rational(str(y)) for y in Y]
        chi2 = -sp.expand_log(sp.log(density(MultivariateNormal("M", mean, cov))(*measured)), force=True)
        (line,) = sp.solve([sp.diff(chi2, a), sp.diff(chi2, b)], (a, b), dict=True)
        self.assertGreater(abs(line[a] - line[b]), 0.1)
        point, _, dataset = line_case()
        for names in orders(point):
            m = ms.from_document(spec("builtin", "gaussian-chi2/line", "gaussian-chi2", names, point), dataset=dataset)
            fit = dict(zip(m.names, intervals.Problem(m, "b").fit().x))
            with self.subTest(order=names):
                self.assertAlmostEqual(fit["a"], float(line[a]), delta=1e-4)
                self.assertAlmostEqual(fit["b"], float(line[b]), delta=1e-4)

    def test_shape_nuisances(self):
        p = {"A": 1.2, "alpha": 1.0, "beta": -1.0}
        nu = [1.2 * 1.1 * s + 0.8 * b for s, b in ((5.0, 20.0), (8.0, 10.0))]
        full = -sum(stats.poisson.logpmf(n, v) for n, v in zip((27, 15), nu)) - 2 * stats.norm.logpdf(1.0)
        dropped = sum(math.lgamma(n + 1) for n in (27, 15)) + math.log(2 * math.pi)
        for signal_first in (True, False):
            with self.subTest(signal_first=signal_first):
                m = ms.from_document(count_card("likelihood-limits-shape", signal_first, True))
                self.assertAlmostEqual(m.nll(p), float(full - dropped), delta=1e-6)

    def test_shape_toys_generate_at_the_named_nuisances(self):
        for kind in ("plug-in", "conditional-fixed-aux"):
            m = [ms.from_document(count_card("likelihood-limits-shape", first, True)) for first in (True, False)]
            got = [dict(zip(x.names, x.toy_generator(kind, {"A": 1.2, "alpha": 0.4, "beta": -0.8})(random.Random(1), 0)
                            .theta_gen)) for x in m]
            for n in got[0]:
                self.assertAlmostEqual(got[0][n], got[1][n], delta=1e-5)
            if kind == "plug-in":
                self.assertEqual(got[0], {"A": 1.2, "alpha": 0.4, "beta": -0.8})


if __name__ == "__main__":
    unittest.main()
