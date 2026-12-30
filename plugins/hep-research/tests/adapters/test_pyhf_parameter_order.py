"""pyhf-workspace adapter of model-spec (adapters/pyhf-combine/assets/model_card.py): parameters keep their meaning.

pyhf orders parameters by modifier type (normfactor before normsys) and then by first use, going through the channels
and samples in alphabetical order; a card without a parameter table keeps the card's own order (the poi first). The
adapter handed theta over by position, so a free normalization on a sample "background" was evaluated as the poi of a
sample "signal", with no error.

Oracle: scipy.stats Poisson and normal densities of a two-bin model whose expected counts are written out here. The
normalization nuisances are evaluated at 0 and +-1 only, where the factor is 1, hi or lo by definition of normsys, so no
interpolation formula enters. Tolerance, fixed before the first run: 1e-8 absolute on -ln L (values below 1e4).
  RealPyhf  runs only where pyhf is installed (the optional pyhf job of CI), otherwise skipped and unverified;
  StandIn   always runs where NumPy and SciPy are: a minimal pyhf stand-in with pyhf 0.7.6's order. It checks the
            adapter's bookkeeping, not pyhf.
All inputs SYNTHETIC."""
import importlib.util
import math
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "adapters" / "pyhf-combine" / "assets"))
sys.dont_write_bytecode = True

try:
    import numpy as np
    from scipy import optimize, stats
except ImportError:
    np = None
HAVE_PYHF = np is not None and importlib.util.find_spec("pyhf") is not None

SIGNAL, FREE, FIRST, SECOND = [4000.0, 1000.0], [2500.0, 7000.0], [900.0, 300.0], [200.0, 1500.0]
HI_LO = {"zeta": (1.2, 0.9), "eta": (1.05, 0.7)}
OBSERVED = [7600.0, 9800.0]
NAMES = ("mu", "zeta", "b", "eta")                        # order of the card
PYHF_ORDER = ("b", "mu", "eta", "zeta")
POINTS = [dict(mu=1.0, b=1.0, zeta=0.0, eta=0.0), dict(mu=1.3, b=0.8, zeta=0.0, eta=0.0),
          dict(mu=0.5, b=1.4, zeta=1.0, eta=0.0), dict(mu=1.1, b=0.9, zeta=0.0, eta=1.0),
          dict(mu=0.9, b=1.2, zeta=-1.0, eta=1.0), dict(mu=2.0, b=0.6, zeta=1.0, eta=-1.0)]


def card(table=None):
    def con(p):
        return {"type": "constrained-normalization", "parameter": p, "hi": HI_LO[p][0], "lo": HI_LO[p][1]}
    doc = {"poi": "mu", "ensemble": "plug-in",
           "channels": [{"name": "c", "role": "signal-region", "observed": list(OBSERVED)}],
           "samples": [{"name": "s", "channel": "c", "yields": SIGNAL, "modifiers": [{"type": "poi", "parameter": "mu"}]},
                       {"name": "z", "channel": "c", "yields": FIRST, "modifiers": [con("zeta")]},
                       {"name": "f", "channel": "c", "yields": FREE,
                        "modifiers": [{"type": "free-normalization", "parameter": "b"}]},
                       {"name": "e", "channel": "c", "yields": SECOND, "modifiers": [con("eta")]}],
           "constraints": [{"parameter": p, "kind": "auxiliary-measurement", "aux_id": p + "-aux", "form": "gaussian"}
                           for p in ("zeta", "eta")],
           "nll": {"family": "binned-poisson", "constants": "full",
                   "implementation": {"kind": "adapter", "ref": "pyhf-workspace"}}}
    if table:
        doc["parameters"] = [{"name": n, "role": "poi" if n == "mu" else "nuisance", "init": POINTS[0][n]} for n in table]
    return doc


def expected(p):
    f = {n: 1.0 if p[n] == 0 else HI_LO[n][0] if p[n] == 1 else HI_LO[n][1] for n in HI_LO}
    return [p["mu"] * s + p["b"] * b + f["zeta"] * z + f["eta"] * e for s, b, z, e in zip(SIGNAL, FREE, FIRST, SECOND)]


def scipy_nll(p):
    return -float(sum(stats.poisson.logpmf(n, v) for n, v in zip(OBSERVED, expected(p)))
                  + stats.norm.logpdf(p["zeta"]) + stats.norm.logpdf(p["eta"]))


def stand_in():
    """The few pyhf calls of the adapter, with parameters ordered as pyhf 0.7.6 does."""
    class Config:
        def __init__(self, spec):
            free, constrained = {}, {}      # dicts keep the order of first use
            for c in sorted(spec["channels"], key=lambda c: c["name"]):
                for s in sorted(c["samples"], key=lambda s: s["name"]):
                    for m in sorted(s["modifiers"], key=lambda m: m["name"]):
                        (free if m["type"] == "normfactor" else constrained)[m["name"]] = None
            self.par_order, self.auxdata_order = [*free, *constrained], list(constrained)
            self.poi_name = spec["measurements"][0]["config"]["poi"]

        def par_slice(self, name):
            i = self.par_order.index(name)
            return slice(i, i + 1)

        def param_set(self, name):
            return types.SimpleNamespace(pdf_type="normal")

        def suggested_init(self):
            return [0.0 if n in self.auxdata_order else 1.0 for n in self.par_order]

        def suggested_bounds(self):
            return [(-5.0, 5.0) if n in self.auxdata_order else (0.0, 50.0) for n in self.par_order]

    class Model:
        def __init__(self, spec):
            self.spec, self.config = spec, Config(spec)

        def expected_actualdata(self, th):
            v = dict(zip(self.config.par_order, th))
            out = np.zeros(2)
            for s in self.spec["channels"][0]["samples"]:
                f = 1.0
                for m in s["modifiers"]:
                    t = v[m["name"]]    # a smooth interpolation, exact at 0 and +-1
                    f *= t if m["type"] == "normfactor" else math.exp(
                        0.5 * t * (t + 1) * math.log(m["data"]["hi"]) + 0.5 * t * (t - 1) * math.log(m["data"]["lo"]))
                out += f * np.asarray(s["data"])
            return out

        def logpdf(self, th, counts):
            aux = [th[self.config.par_order.index(n)] for n in self.config.auxdata_order]
            return [float(stats.poisson.logpmf(counts[:2], self.expected_actualdata(th)).sum()
                          + stats.norm.logpdf(np.asarray(counts[2:]) - np.asarray(aux)).sum())]

    class Workspace:
        def __init__(self, spec):
            self.spec = spec

        def model(self, **_):
            return Model(self.spec)

        def observed_and_aux(self, model):
            return list(self.spec["observations"][0]["data"]) + [0.0] * len(model.config.auxdata_order)
    setattr(Workspace, "data", Workspace.observed_and_aux)     # pyhf's own method name
    mod = types.ModuleType("pyhf")
    mod.Workspace, mod.set_backend, mod.__version__ = Workspace, lambda *a: None, "stand-in"
    return mod


def free_card(rng, names=("mu", "nu_b"), samples=("signal", "background")):
    """Two-bin card with free normalizations only: names[i] scales samples[i]; samples listed in this order."""
    yields = {n: [float(rng.integers(500, 5000)), float(rng.integers(500, 5000))] for n in names}
    doc = card()
    doc.update(constraints=[], samples=[
        {"name": s, "channel": "c", "yields": yields[n],
         "modifiers": [{"type": "poi" if n == "mu" else "free-normalization", "parameter": n}]}
        for n, s in zip(names, samples)])
    return doc, yields


class Order:
    def test_free_normalizations_by_name_whatever_the_names(self):
        """The sample names decide pyhf's order, not the parameter names: signal and background, then random names."""
        from core.stats import model_spec as ms
        import model_card  # noqa: F401
        rng = np.random.default_rng(20261224)
        cases = [free_card(rng)] + [free_card(rng, ("mu", *rng.permutation(["a", "k", "z"])),
                                              tuple(rng.permutation(["p", "q", "r", "t"]))) for _ in range(20)]
        for k, (doc, yields) in enumerate(cases):
            m = ms.from_document(doc)
            point = {n: float(rng.uniform(0.5, 1.5)) for n in m.names}
            want = -sum(stats.poisson.logpmf(n, sum(point[p] * yields[p][i] for p in yields))
                        for i, n in enumerate(OBSERVED))
            with self.subTest(case=k, samples=[s["name"] for s in doc["samples"]]):
                self.assertAlmostEqual(m.nll(point), float(want), delta=1e-8)

    def model(self, table=None):
        from core.stats import model_spec as ms
        import model_card  # noqa: F401  (registers the adapter)
        return ms.from_document(card(table))

    def test_nll_by_name_against_scipy(self):
        m = self.model()
        self.assertEqual(set(m.names), set(NAMES))
        for p in POINTS:
            with self.subTest(point=p):
                self.assertAlmostEqual(m.nll(p), scipy_nll(p), delta=1e-8)
                self.assertAlmostEqual(m.nll([p[n] for n in m.names]), scipy_nll(p), delta=1e-8)

    def test_a_table_in_pyhf_order_gives_the_same_values(self):
        m, t = self.model(), self.model(PYHF_ORDER)
        for p in POINTS:
            self.assertAlmostEqual(m.nll(p), t.nll(p), delta=1e-9)

    def test_toys_are_generated_at_the_named_values(self):
        m = self.model()
        for p in POINTS[1:]:
            toy = m.toy_generator("plug-in", p)(np.random.default_rng(1), 0)
            with self.subTest(point=p):
                self.assertEqual(dict(zip(m.names, toy.theta_gen)), p)
                for n, v in zip(toy.main["pyhf_data"], expected(p)):
                    self.assertLess(abs(n - v), 6 * math.sqrt(v))

    def test_best_fit_against_the_sympy_solution(self):
        """Oracle (symbolic): SymPy solves the two likelihood equations of sympy.stats' Poisson densities for the poi mu
        on "signal" and the free normalization b on "background", in exact rationals; the solution is unique. The fit
        of the card returns those values under those names (1e-3), whatever the sample names; negative control: the
        exchanged values have a higher -ln L."""
        try:
            import sympy as sp
            from sympy.stats import Poisson, density
        except ImportError:
            self.skipTest("SymPy is not installed")
        from core.stats import intervals, model_spec as ms
        import model_card  # noqa: F401  (registers the adapter)
        mu, b, rate = sp.symbols("mu b rate", positive=True)
        scores = []
        for i, n in enumerate(OBSERVED):
            nu = mu * int(SIGNAL[i]) + b * int(FREE[i])
            minus_log = -sp.expand_log(sp.log(density(Poisson("N", rate))(int(n))), force=True)
            scores.append((sp.diff(minus_log, rate).subs(rate, nu), nu))
        solution = sp.solve([s * nu for s, nu in scores], (mu, b), dict=True)
        self.assertEqual(len(solution), 1)
        want = {"mu": float(solution[0][mu]), "b": float(solution[0][b])}
        self.assertGreater(abs(want["mu"] - want["b"]), 0.05)
        for names in (("signal", "background"), ("background", "signal")):      # pyhf's order is that of these names
            doc = card()
            doc.update(constraints=[], samples=[
                {"name": names[0], "channel": "c", "yields": SIGNAL, "modifiers": [{"type": "poi", "parameter": "mu"}]},
                {"name": names[1], "channel": "c", "yields": FREE,
                 "modifiers": [{"type": "free-normalization", "parameter": "b"}]}])
            m = ms.from_document(doc)
            with self.subTest(samples=names):
                got = dict(zip(m.names, intervals.Problem(m).fit().x))
                for name, value in want.items():
                    self.assertAlmostEqual(got[name], value, delta=1e-3)
                self.assertGreater(m.nll({"mu": want["b"], "b": want["mu"]}), m.nll(want) + 1.0)

    def test_conditional_toys_against_the_sympy_root(self):
        """Oracle (symbolic): at mu = 1.4 the likelihood equation of b (sympy.stats' Poisson densities) is a quadratic
        with one positive root, which SymPy gives in radicals. The toys are generated there: with a small background
        (root near 83, above the 50 that pyhf suggests; 1e-2) and from a start on each bound of the table (1e-4). A root
        outside the table's bounds is replaced by the bound (the derivative there points outward)."""
        try:
            import sympy as sp
            from sympy.stats import Poisson, density
        except ImportError:
            self.skipTest("SymPy is not installed")
        b, rate = sp.symbols("b rate", positive=True)

        def slope(background):
            out = 0
            for n, s, y in zip((6600, 7600), (4000, 1000), background):
                nu = sp.Rational(7, 5) * s + b * y
                out += sp.diff(-sp.expand_log(sp.log(density(Poisson("N", rate))(n)), force=True), rate).subs(rate, nu) * y
            return sp.together(out)

        def root(background):
            found = sp.solve(sp.numer(slope(background)), b)
            self.assertEqual(len(found), 1)          # b is positive: the other root of the quadratic is negative
            return float(found[0])
        self.assertGreater(root((25, 70)), 50.0)
        self.assertAlmostEqual(self.conditional(background=(25.0, 70.0))["b"], root((25, 70)), delta=1e-2)
        best = root((2500, 7000))
        for start in (0.0, 3.0):
            got = self.conditional({"lower": 0.0, "upper": 3.0, "init": start}, start=start)
            self.assertAlmostEqual(got["b"], best, delta=1e-4)
        self.assertLess(best, 0.95)
        self.assertGreater(slope((2500, 7000)).subs(b, sp.Rational(19, 20)), 0)
        self.assertEqual(self.conditional({"lower": 0.95})["b"], 0.95)

    def conditional(self, rows=None, background=(2500.0, 7000.0), mu=1.4, start=1.0):
        """theta_gen of a conditional toy for poi mu on [4000, 1000] and a free normalization b, counts 6600, 7600."""
        from core.stats import model_spec as ms
        import model_card  # noqa: F401
        doc = card()
        doc.update(constraints=[], samples=[
            {"name": "signal", "channel": "c", "yields": [4000.0, 1000.0], "modifiers": [{"type": "poi", "parameter": "mu"}]},
            {"name": "background", "channel": "c", "yields": list(background),
             "modifiers": [{"type": "free-normalization", "parameter": "b"}]}])
        doc["channels"][0]["observed"] = [6600.0, 7600.0]
        if rows:
            doc["parameters"] = [{"name": "b", "role": "nuisance", "init": 1.0, **rows}, {"name": "mu", "role": "poi", "init": 1.0}]
        m = ms.from_document(doc)
        toy = m.toy_generator("conditional-fixed-aux", {"mu": mu, "b": start})(np.random.default_rng(1), 0)
        return dict(zip(m.names, toy.theta_gen))

    def test_toys_use_the_roles_and_bounds_of_the_table(self):
        def slope(b, y=(2500.0, 7000.0)):       # d(-ln L)/db at mu = 1.4
            return sum(v - n * v / (1.4 * s + b * v) for v, n, s in zip(y, (6600.0, 7600.0), (4000.0, 1000.0)))
        best = optimize.brentq(slope, 0.1, 5.0, xtol=1e-12)
        self.assertAlmostEqual(self.conditional()["b"], best, delta=1e-4)
        self.assertEqual(self.conditional({"role": "fixed"}), {"mu": 1.4, "b": 1.0})
        self.assertGreater(0.95, best)          # so the best fit within the bound is the bound itself
        self.assertEqual(self.conditional({"lower": 0.95})["b"], 0.95)

    def test_toys_are_not_stopped_at_the_limits_of_pyhf(self):
        """pyhf suggests b < 50; the card does not. The best fit is the root of the derivative, near 83."""
        def slope(b):
            return sum(v - n * v / (1.4 * s + b * v) for v, n, s in zip((25.0, 70.0), (6600.0, 7600.0), (4000.0, 1000.0)))
        best = optimize.brentq(slope, 10.0, 500.0, xtol=1e-10)
        self.assertGreater(best, 50.0)
        self.assertAlmostEqual(self.conditional(background=(25.0, 70.0))["b"], best, delta=1e-2)

    def test_a_start_on_a_bound_is_released(self):
        want = self.conditional()["b"]
        for start in (0.0, 5e-5, 3.0):
            self.assertAlmostEqual(self.conditional({"lower": 0.0, "upper": 3.0, "init": start}, start=start)["b"], want,
                                   delta=1e-4)
        for gap in (5e-5, 9e-5):        # the best fit just inside a bound
            self.assertAlmostEqual(self.conditional({"lower": want - gap})["b"], want, delta=1e-5)

    def test_the_conditional_fit_holds_the_poi(self):
        m = self.model()
        toy = m.toy_generator("conditional-fixed-aux", POINTS[1])(np.random.default_rng(1), 0)
        got = dict(zip(m.names, toy.theta_gen))
        self.assertEqual(got["mu"], POINTS[1]["mu"])
        self.assertNotEqual(got["b"], POINTS[1]["b"])
        self.assertLess(m.nll(got), m.nll(POINTS[1]))


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class BoundedMinimum(unittest.TestCase):
    """model_card.bounded_minimum against the KKT conditions with analytic
    derivatives of a Poisson likelihood with linear yields (convex, so they are sufficient)."""

    def test_random_cards_satisfy_the_kkt_conditions(self):
        import model_card
        rng = np.random.default_rng(20261224)
        at_bound = 0
        for _ in range(150):
            k = int(rng.integers(1, 4))
            y, s = rng.uniform(100, 5000, (k, k + 1)), rng.uniform(100, 5000, k + 1)
            n = rng.poisson(s + rng.uniform(0, 1.5, k) @ y)
            lo, hi = np.zeros(k), np.where(rng.random(k) < 0.5, np.inf, 1.2)

            def f(x):
                v = s + np.asarray(x) @ y
                return float(np.sum(v - n * np.log(v))) if np.all(v > 0) else math.inf
            start = np.where(rng.random(k) < 0.4, lo, np.where(np.isfinite(hi) & (rng.random(k) < 0.4), hi, 1.0))
            x = np.array(model_card.bounded_minimum(f, start, [(a, None if np.isinf(b) else b) for a, b in zip(lo, hi)]))
            v = s + x @ y
            g, info = y @ (1 - n / v), (y * n / v ** 2) @ y.T
            free = (x > lo) & (x < hi)
            at_bound += int((~free).sum())
            self.assertTrue(np.all(g[x <= lo] >= 0) and np.all(g[x >= hi] <= 0))
            if free.any():
                edm = 0.5 * float(g[free] @ np.linalg.solve(info[np.ix_(free, free)], g[free]))
                self.assertLess(edm, 1e-6)
        self.assertGreater(at_bound, 20)

    def test_scale_of_a_free_normalization(self):
        """The nominal yield Y only sets the unit of its normalization x: x Y is the closed-form best yield, n - b."""
        import model_card
        from core.stats.toy_ensemble import EnsembleError
        for y in (1.0, 1e3, 1e5, 1e6, 1e8):
            for n, b in ((120.0, 100.0), (8.0, 3.0), (5000.0, 10.0)):
                with self.subTest(nominal=y, n=n):
                    def f(z):
                        v = z[0] * y + b
                        return v - n * math.log(v) + 0.5 * z[1] ** 2 if v > 0 else math.inf
                    try:
                        x = model_card.bounded_minimum(f, [1.0, 0.5], [(0.0, None), (-5.0, 5.0)])
                    except EnsembleError as exc:
                        self.fail(str(exc))
                    self.assertAlmostEqual((x[0] * y - (n - b)) / math.sqrt(n), 0.0, delta=1e-3)
                    self.assertAlmostEqual(x[1], 0.0, delta=1e-3)

    def test_free_normalization_against_sympy(self):
        import model_card
        from core.stats.toy_ensemble import EnsembleError
        try:
            import sympy as sp
        except ImportError:
            self.skipTest("SymPy is needed")
        x, y, n, b = sp.symbols("x y n b", positive=True)
        best = sp.solve(sp.diff(x * y + b - n * sp.log(x * y + b), x), x)[0]
        for nominal in (1e3, 1e5, 1e6):
            with self.subTest(nominal=nominal):
                want = float(best.subs({y: nominal, n: 8, b: 3}))
                try:
                    got = model_card.bounded_minimum(lambda z: z[0] * nominal + 3 - 8 * math.log(z[0] * nominal + 3) if z[0] * nominal > -3
                                                     else math.inf, [1.0], [(0.0, None)])[0]
                except EnsembleError as exc:
                    self.fail(str(exc))
                self.assertAlmostEqual((got - want) * nominal / math.sqrt(8), 0.0, delta=1e-3)

    def test_two_normalizations_of_different_size_against_scipy(self):
        import model_card
        from core.stats.toy_ensemble import EnsembleError
        from scipy.optimize import root
        s, n = np.array([[3e5, 1e5], [20.0, 300.0]]), np.array([150.0, 260.0])

        def f(z):
            v = np.asarray(z) @ s + 5.0
            return float(np.sum(v - n * np.log(v))) if np.all(v > 0) else math.inf
        want = root(lambda t: (t / np.array([1e5, 100.0])) @ s + 5.0 - n, [1.0, 1.0]).x / np.array([1e5, 100.0])  # saturated
        try:
            x = np.array(model_card.bounded_minimum(f, [1.0, 1.0], [(0.0, None), (0.0, None)]))
        except EnsembleError as exc:
            self.fail(str(exc))
        err = np.sqrt(np.diag(np.linalg.inv((s / n) @ s.T)))
        self.assertTrue(np.all(np.abs(x - want) < 1e-3 * err), (x, want, err))

    def test_control_a_step_wider_than_the_error_misses_the_curvature(self):
        def f(x):
            return 1e6 * x + 100 - 120 * math.log(1e6 * x + 100)
        h, exact = 1e-4, 1e12 / 120
        self.assertGreater(abs((f(2.1e-4 + h) - 2 * f(2.1e-4) + f(2.1e-4 - h)) / h ** 2 / exact - 1), 0.1)

    def test_a_flat_direction_keeps_its_value_and_no_minimum_is_refused(self):
        import model_card
        from core.stats.toy_ensemble import EnsembleError
        x = model_card.bounded_minimum(lambda z: (z[0] - 2.0) ** 2, [0.0, 0.7], [(0.0, None), (0.0, None)])
        self.assertAlmostEqual(x[0], 2.0, delta=1e-5)
        self.assertEqual(x[1], 0.7)
        with self.assertRaises(EnsembleError):
            model_card.bounded_minimum(lambda z: -z[0], [1.0], [(0.0, None)])
        with self.assertRaises(EnsembleError):
            model_card.bounded_minimum(lambda z: math.nan, [1.0], [(0.0, None)])


class Auxiliary:
    """Auxiliary values of a card whose constraints list (zeta, eta); pyhf reads (eta, zeta)."""
    AUX = {"zeta": 0.5, "eta": -2.0}
    POINT = {"mu": 1.3, "b": 0.8, "zeta": 1.0, "eta": -1.0}     # different nuisances: an exchange changes -ln L

    def nll(self, dataset, table=None):
        import model_card  # noqa: F401  (registers the adapter)
        from core.stats import model_spec
        return model_spec.from_document(card(table), dataset=dataset).nll(self.POINT)

    def wanted(self):
        return scipy_nll(self.POINT) + sum(0.5 * (self.POINT[n] - a) ** 2 - 0.5 * self.POINT[n] ** 2 for n, a in self.AUX.items())

    def test_a_list_is_never_read_in_another_order(self):
        from core.stats import model_spec
        try:
            got = self.nll({"aux": [self.AUX["zeta"], self.AUX["eta"]]})
        except model_spec.ModelSpecError as exc:
            self.assertIn("by name", str(exc))
        else:
            self.assertAlmostEqual(got, self.wanted(), delta=1e-6)

    def test_values_by_name(self):
        from core.stats import model_spec
        for table in (None, PYHF_ORDER):
            self.assertAlmostEqual(self.nll({"aux": self.AUX}, table), self.wanted(), delta=1e-6)
        m = model_spec.from_document(card(), dataset={"aux": self.AUX})
        self.assertEqual(m.aux_names, ("eta", "zeta"))
        self.assertEqual(m.blocks["pyhf_data"][-2:], [-2.0, 0.5])

    def test_refusals(self):
        from core.stats import model_spec
        for dataset in ({"aux": {"zeta": 0.5}}, {"aux": [1.0]}, {"aux": self.AUX, "pyhf_data": [1.0, 1.0, 0.0, 0.0]}):
            with self.subTest(dataset=dataset), self.assertRaises(model_spec.ModelSpecError):
                self.nll(dataset)


class StandIn(Order, Auxiliary, unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(sys.modules, {"pyhf": stand_in()})
        patch.start()
        self.addCleanup(patch.stop)


@unittest.skipUnless(HAVE_PYHF, "pyhf is an optional dependency")
class RealPyhf(Order, Auxiliary, unittest.TestCase):
    def test_pyhf_orders_as_the_stand_in(self):
        import model_card
        import pyhf
        model = pyhf.Workspace(model_card.to_pyhf(card())).model()
        self.assertEqual(tuple(model.config.par_order), PYHF_ORDER)
        rng = np.random.default_rng(5)
        cards = [card(), free_card(rng)[0]] + [free_card(rng, ("mu", "a", "z"), tuple(rng.permutation(["p", "q", "r"])))[0]
                                               for _ in range(6)]
        for doc in cards:
            spec = model_card.to_pyhf(doc)
            real, own = pyhf.Workspace(spec).model().config, stand_in().Workspace(spec).model().config
            with self.subTest(samples=[s["name"] for s in doc["samples"]]):
                self.assertEqual(list(real.par_order), own.par_order)
                self.assertEqual(list(real.auxdata_order), own.auxdata_order)
        self.assertEqual(list(pyhf.Workspace(model_card.to_pyhf(cards[1])).model().config.par_order), ["nu_b", "mu"])


if __name__ == "__main__":
    unittest.main()
