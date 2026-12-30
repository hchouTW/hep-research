"""Data whose -ln L has several minima (systematics with up and down templates on one side, or nuisances that share an excess): the
lowest one is used, in every tool. The expected numbers come from a second likelihood here (NumPy, SciPy minimizers, many
starts), not from the plugin's fitter."""
import functools
import io
import json
import math
import random
import statistics
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

from core.stats import intervals as iv  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402

try:
    import numpy
    from scipy import optimize
except ImportError:
    numpy = optimize = None
try:
    import sympy
except ImportError:
    sympy = None

CARDS = json.loads((Path(__file__).parent / "fixtures" / "several_minima.json").read_text(encoding="utf-8"))


class Second:
    """-ln L of a card, relative to its saturated value, in NumPy; code4 from its six conditions."""

    def __init__(self, doc):
        self.doc, self.names = doc, [p["name"] for p in doc["parameters"]]
        self.start = [p["init"] for p in doc["parameters"]]
        self.width = {c["parameter"]: (c["form"], c["width"]) for c in doc["constraints"]}
        self.limits = [(p.get("lower"), p.get("upper")) for p in doc["parameters"]]
        self.centre = {c["parameter"]: 1.0 if c["form"] == "poisson" else 0.0 for c in doc["constraints"]}

    def on(self, counts, centre):
        """The same likelihood of other counts and auxiliary values."""
        other = Second(json.loads(json.dumps(self.doc)))
        for channel in other.doc["channels"]:
            channel["observed"] = [counts.pop(0) for _ in channel["observed"]]
        other.centre = dict(centre)
        return other

    def counts(self, x):
        """The expected counts at x: the derivative of -ln L in them is not needed, so they are summed here once more."""
        at, out = dict(zip(self.names, x)), []
        for channel in self.doc["channels"]:
            out += self.means(at, channel)
        return out

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def inner(hi, lo):
        a, b = math.log(hi), math.log(lo)
        rows, rhs = [], []
        for s, v, d in ((1.0, hi, a), (-1.0, lo, -b)):
            rows += [[s ** k for k in range(1, 7)], [k * s ** (k - 1) for k in range(1, 7)], [k * (k - 1) * s ** max(k - 2, 0) for k in range(1, 7)]]
            rhs += [v - 1, d * v, d * d * v]
        return [float(c) for c in numpy.linalg.solve(rows, rhs)]

    def code4(self, t, hi, lo):
        if abs(t) >= 1:
            return hi ** t if t > 0 else lo ** -t
        return 1 + sum(c * t ** (k + 1) for k, c in enumerate(self.inner(hi, lo)))

    def means(self, at, channel):
        nu = [0.0] * len(channel["observed"])
        for sample in self.doc["samples"]:
            if sample["channel"] == channel["name"]:
                factor = 1.0
                for m in sample["modifiers"]:
                    t = at[m["parameter"]]
                    form, width = self.width.get(m["parameter"], (None, None))
                    if form == "gaussian":
                        factor *= self.code4(t, m.get("hi", 1 + (width or 0)), m.get("lo", 1 - (width or 0)))
                    elif form == "lognormal":
                        factor *= (1 + width) ** t
                    else:
                        factor *= t
                nu = [v + factor * y for v, y in zip(nu, sample["yields"])]
        return nu

    def __call__(self, x):
        at = dict(zip(self.names, x))
        if any((lo is not None and v < lo) or (hi is not None and v > hi) for v, (lo, hi) in zip(x, self.limits)):
            return math.inf
        total = 0.0
        for channel in self.doc["channels"]:
            nu = self.means(at, channel)
            if min(nu) <= 0:
                return math.inf
            total += math.fsum(v - k + (k * math.log(k / v) if k else 0.0) for v, k in zip(nu, channel["observed"]))
        for name, (form, width) in self.width.items():
            t = at[name]
            if form == "poisson":
                if t <= 0:
                    return math.inf
                a = self.centre[name]
                total += (t - a - a * math.log(t / a)) / width ** 2
            else:
                total += 0.5 * (t - self.centre[name]) ** 2
        return total

    def lowest(self, mu=None, near=(), starts=5, seed=1):
        """The lowest -ln L (at the POI mu) of SciPy's Powell and Nelder-Mead searches from the given points and random ones."""
        rng = random.Random(seed)
        free = [i for i, n in enumerate(self.names) if mu is None or n != "mu"]

        def f(z):
            x = list(self.start)
            for i, v in zip(free, z):
                x[i] = v
            if mu is not None:
                x[self.names.index("mu")] = mu
            v = self(x)
            return v if math.isfinite(v) else 1e12
        points = [list(p) for p in near]
        for _ in range(starts):
            points.append([rng.gauss(0, 1.5) if self.width.get(n, ("", 0))[0] == "gaussian" else v for n, v in zip(self.names, near[0])])
        best = math.inf
        for p in points:
            z = [p[i] for i in free]
            for method in ("Nelder-Mead", "Powell", "Nelder-Mead"):
                z = optimize.minimize(f, z, method=method, options={"maxiter": 1200 if method[0] == "N" else 20}).x
            best = min(best, f(z))
        return best


def run(command, doc, *options):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "card.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            code = iv.main([command, "--model", str(path), *options])
    return code, json.loads(out.getvalue())


def one_bin(hi, lo, observed, others=()):
    """One region with background 1e4 and signal 100 mu, and one without signal; the systematic acts on both."""
    shift = {"type": "constrained-normalization", "parameter": "t", "hi": hi, "lo": lo}
    return {"schema_version": "1.0", "name": "card", "poi": "mu", "channels": [
        {"name": "a", "role": "signal-region", "observed": [observed[0]]}, {"name": "b", "role": "control-region", "observed": [observed[1]]}],
        "samples": [{"name": "s", "channel": "a", "yields": [100.0], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                    {"name": "x", "channel": "a", "yields": [10000.0], "modifiers": [shift, *others]},
                    {"name": "y", "channel": "b", "yields": [10000.0], "modifiers": [shift]}],
        "constraints": [{"parameter": "t", "form": "gaussian", "aux_id": "a0", "width": 0.1}],
        "parameters": [{"name": "mu", "role": "poi", "init": 1.0}, {"name": "t", "role": "nuisance", "constraint": "a0", "init": 0.0}]}


def random_card(rng):
    """Two channels, two backgrounds, two or three systematics of 1 to 10 %, most with up and down on one side."""
    names = [f"n{i}" for i in range(rng.choice((2, 3)))]
    shifts = {}
    for n in names:
        w, side = rng.uniform(0.01, 0.1), rng.choice((1, -1))
        shifts[n] = {"type": "constrained-normalization", "parameter": n, "hi": 1 + side * w,
                     "lo": 1 + (side * w * rng.uniform(0.1, 0.6) if rng.random() < 0.8 else -side * w)}
    counts = 10 ** rng.uniform(2, 5)
    channels, samples = [], []
    truth = {n: rng.gauss(0, 1) for n in names}
    for c in ("a", "b"):
        rows = [("bkg", [counts * rng.uniform(0.5, 1.5) for _ in range(2)], names)] + (
            [("sig", [counts * rng.uniform(0.1, 1.0) for _ in range(2)], names[:1])] if c == "a" else [])
        nu = [0.0, 0.0]
        for kind, yields, used in rows:
            factor = math.prod(shifts[n]["hi"] ** truth[n] if truth[n] > 0 else shifts[n]["lo"] ** -truth[n] for n in used)
            nu = [v + factor * y for v, y in zip(nu, yields)]
            samples.append({"name": kind + c, "channel": c, "yields": yields, "modifiers": [shifts[n] for n in used] + (
                [{"type": "poi", "parameter": "mu"}] if kind == "sig" else [])})
        channels.append({"name": c, "role": "signal-region" if c == "a" else "control-region",
                         "observed": [max(0, round(rng.gauss(v, math.sqrt(v)))) for v in nu]})
    return {"schema_version": "1.0", "name": "card", "poi": "mu", "channels": channels, "samples": samples,
            "constraints": [{"parameter": n, "form": "gaussian", "aux_id": f"a{n}", "width": 0.1} for n in names],
            "parameters": [{"name": "mu", "role": "poi", "init": 1.0}] + [
                {"name": n, "role": "nuisance", "constraint": f"a{n}", "init": 0.0} for n in names]}


@unittest.skipIf(numpy is None, "needs numpy and scipy")
class LowestMinimum(unittest.TestCase):
    def test_profile_ends_rise_by_the_level_on_the_lowest_branch(self):
        """Oracle: the second likelihood at both ends. The branch of the old lower end was 2.9 above the lowest one there."""
        code, out = run("profile", CARDS["profile"], "--cl", "0.95")
        self.assertEqual(code, 0)
        second = Second(CARDS["profile"])
        hat = list(out["global_fit"]["theta"].values())
        least = second.lowest(None, [hat])
        for key in ("lower", "upper"):
            self.assertAlmostEqual(2.0 * (second.lowest(out["interval"][key], [hat]) - least), 3.8414588, delta=2e-3)
        self.assertAlmostEqual(out["interval"]["lower"], 1.11554, delta=2e-5)

    def test_the_scan_goes_on_from_an_end_that_is_not_on_the_lowest_branch(self):
        """Oracle: the second likelihood. The scan first ends at 0.1367, where the lowest branch rises by less than the level."""
        problem, second = iv.Problem(ms.from_document(CARDS["branch"])), Second(CARDS["branch"])
        glob = problem.fit(None)
        end = iv.profile_interval(problem, glob, 0.95, "unified", 0.005)["lower"]
        self.assertAlmostEqual(end, 0.13506, delta=1e-4)
        rise = second.lowest(end, [problem.profile(None, end, glob).x]) - second.lowest(None, [glob.x])
        self.assertAlmostEqual(2.0 * rise, 3.8414588, delta=0.002)

    def test_expected_limits_take_the_lowest_minimum_of_the_asimov_data(self):
        """Oracle: the second likelihood on the Asimov data set, whose q at each expected limit is the square of
        Phi^-1(1 - alpha Phi(N)) + N (CCGV 2011, section 4.3). Without the search the median of the first card was 2.013, and the
        -1 sigma limit of the second 0.5584."""
        for key, cl, limits in (("expected_bound", 0.6827, {"median": 2.93668, "+1sigma": 4.42784}),
                                ("expected_correlated", 0.95, {"-1sigma": 0.756846, "median": 1.0698}),
                                ("expected_followed", 0.6827, {"median": 0.00425997, "+1sigma": 0.00695338})):
            code, out = run("cls", CARDS[key], "--cl", str(cl))
            self.assertEqual(code, 0)
            second, at = Second(CARDS[key]), list(out["detail"]["asimov_at"])
            data_at_zero = second.lowest(0.0, [at])
            self.assertAlmostEqual(second(at), data_at_zero, delta=1e-3)
            asimov = second.on(second.counts(at), {n: at[second.names.index(n)] for n in second.width})
            for name, limit in limits.items():
                self.assertAlmostEqual(out["expected"][name], limit, delta=2e-5 * limit)
                n = {"-1sigma": -1.0, "median": 0.0, "+1sigma": 1.0}[name]
                normal = statistics.NormalDist()
                q = 2.0 * asimov.lowest(limit, [at])
                self.assertAlmostEqual(math.sqrt(q), normal.inv_cdf(1.0 - (1.0 - cl) * normal.cdf(n)) + n, delta=2e-3)
            self.assertTrue(any(w.startswith("several-minima") for w in out["warnings"]))

    def test_a_test_far_from_the_best_fit_takes_the_lowest_conditional_fit(self):
        """Oracle: the second likelihood. At mu 0 the nuisances are pulled by 8 to 33 widths; the higher minima gave t = 694.5 on the
        first card and the median limit 0.0993 on the second."""
        code, out = run("lrt", CARDS["far_test"], "--mu0", "0")
        self.assertEqual(code, 0)
        hat, second = list(out["global_fit"]["theta"].values()), Second(CARDS["far_test"])
        self.assertAlmostEqual(out["t"], 2.0 * (second.lowest(0.0, [[0.0, 7.5, -5.1, -0.2, 0.0], hat]) - second.lowest(None, [hat])), delta=0.01)
        self.assertAlmostEqual(out["t"], 409.62, delta=0.02)
        code, out = run("cls", CARDS["far"], "--cl", "0.6827")
        self.assertEqual(code, 0)
        at, second = list(out["detail"]["asimov_at"]), Second(CARDS["far"])
        self.assertAlmostEqual(second(at), second.lowest(0.0, [[0.0, 0.0, 32.75, -30.2]]), delta=0.02)
        self.assertAlmostEqual(out["expected"]["median"], 0.0601022, delta=1e-5)
        self.assertTrue(any("8 standard deviations" in w for w in out["warnings"]), out["warnings"])

    def test_template_fits_use_the_same_search(self):
        """Oracle: scipy's Nelder-Mead from 25 starts on the tool's model. The smaller search ended 3.72 and 4.71 above the minima."""
        import syst_templates as st
        for key, mu in (("templates", 1.7909), ("templates_unseen", 1.2698)):
            ts = st.TemplateSet(CARDS[key])
            fit = st.fit_set(ts, ts.model.n, [0.0] * ts.k, st.Guard(ts, None), -50.0)
            self.assertTrue(fit["ok"])
            self.assertAlmostEqual(fit["mu_hat"], mu, delta=2e-4)
            rng = random.Random(5)

            def f(z, model=ts.model, aux=(0.0,) * ts.k):
                return min(model.nll(z[0], list(z[1:]), model.n, aux), 1e12)
            best = min(optimize.minimize(f, [rng.uniform(0, 3), *(rng.gauss(0, 1.5) for _ in range(ts.k))], method="Nelder-Mead",
                                         options={"maxiter": 3000, "xatol": 1e-6, "fatol": 1e-9}).fun for _ in range(25))
            self.assertLess(fit["nll"], best + 1e-3)

    def test_shape_limits_and_significances_take_the_lowest_minimum(self):
        """Oracle: as above, at mu 0 and at the expected limit on the Asimov counts."""
        from core.stats import likelihood_limits as ll
        doc = CARDS["templates"]
        ts = ll._ShapeModel(*ll._load_shape(doc, asymptotic=True))
        out, q0 = ll.shape_limit(doc, 0.95, 0, 1), ll.shape_significance(doc, 0, 1)
        self.assertEqual(out["status"], "ok")
        rng, asimov = random.Random(6), [float(b) for b in ts.b]

        def least(counts, mu):
            def f(z):
                m, th = (mu, z) if mu is not None else (z[0], z[1:])
                return min(ts.nll(m, list(th), counts, [0.0] * ts.k), 1e12) if m >= 0 else 1e12
            starts = [[*([rng.uniform(0, 3)] if mu is None else []), *(rng.gauss(0, 1.5) for _ in range(ts.k))] for _ in range(25)]
            return min(optimize.minimize(f, s, method="Nelder-Mead", options={"maxiter": 3000, "xatol": 1e-6, "fatol": 1e-9}).fun for s in starts)
        self.assertAlmostEqual(q0["q0_observed"], 2.0 * (least(ts.n, 0.0) - least(ts.n, None)), delta=3e-3)
        median = out["asymptotic_expected_limits"]["cls"]["median"]
        self.assertAlmostEqual(2.0 * (least(asimov, median) - least(asimov, 0.0)), statistics.NormalDist().inv_cdf(0.975) ** 2, delta=5e-3)
        observed = out["asymptotic_observed_upper_limit"]
        self.assertAlmostEqual(2.0 * (least(ts.n, observed) - least(ts.n, None)), statistics.NormalDist().inv_cdf(0.95) ** 2, delta=5e-3)
        self.assertTrue(any(w.startswith("several-minima") for w in out["warnings"]))

    def test_the_goodness_of_fit_takes_the_lowest_minimum(self):
        """Oracle: the smallest of scipy's Nelder-Mead fits from 25 starts of the Poisson and constraint terms. One start gave 2.106."""
        from core.stats import likelihood_limits as ll
        doc = CARDS["goodness_of_fit"]
        model, rng = ll._ShapeModel(*ll._load_shape(doc)), random.Random(8)
        counts = model.n
        saturated = sum(v - v * math.log(v) if v else 0.0 for v in counts)

        def f(z):
            return min(model.nll(1.0, list(z), counts, [0.0] * model.k), 1e12)
        least = min(optimize.minimize(f, [rng.gauss(0, 1.5) for _ in range(model.k)], method="Nelder-Mead",
                                      options={"maxiter": 3000, "xatol": 1e-6, "fatol": 1e-9}).fun for _ in range(25))
        out = ll.shape_gof(doc, 0, 1, 1.0)
        self.assertAlmostEqual(out["statistic"], 2.0 * (least - saturated), delta=2e-3)
        self.assertAlmostEqual(out["statistic"], 1.5735, delta=1e-3)

    @unittest.skipIf(sympy is None, "needs SymPy")
    def test_one_bin_with_a_kinked_template_against_the_exact_minima(self):
        """Oracle: SymPy's roots of the derivative of -ln L, a quadratic on each side of theta = 0, where the background is 100 + 10 theta
        or 100 - 4 theta. The fit stopped at the kink, statistic 21.64."""
        from core.stats import likelihood_limits as ll
        t = sympy.symbols("t", real=True)
        for up, down in ((110, 104), (104, 110), (120, 110)):
            minima = []
            for mean, side in ((100 + (up - 100) * t, 1), (100 + (100 - down) * t, -1)):
                half = mean - 150 * sympy.log(mean) + t ** 2 / 2
                for root in sympy.solve(sympy.numer(sympy.together(sympy.diff(half, t))), t):
                    if root * side > 0 and mean.subs(t, root) > 0:
                        minima.append((float(2 * (half.subs(t, root) - 150 + 150 * sympy.log(150))), float(root)))
            self.assertEqual(len(minima), 2)
            out = ll.shape_gof({"bins": [{"n": 150, "b": 100.0, "s": 1.0}], "nuisances": [
                {"name": "one", "kind": "background_shape", "interpolation": "code0", "up": [float(up)], "down": [float(down)]}]}, 0, 1, 0.0)
            self.assertEqual(out["status"], "ok")
            self.assertAlmostEqual(out["statistic"], min(minima)[0], places=6)
            self.assertAlmostEqual(out["best_fit_nuisances"]["one"], min(minima)[1], places=5)
            self.assertTrue(out["warnings"][0].startswith("several-minima"))

    def test_likelihood_ratio_takes_the_lowest_conditional_fit(self):
        """Oracle: the second likelihood. The old t at 0.25 was 16.2, above the one at 0.30."""
        second, t = Second(CARDS["lrt"]), []
        for mu0 in (0.25, 0.30):
            code, out = run("lrt", CARDS["lrt"], "--mu0", str(mu0))
            self.assertEqual(code, 0)
            t.append(out["t"])
        near = [list(out["global_fit"]["theta"].values())]
        self.assertAlmostEqual(t[0], 2.0 * (second.lowest(0.25, near) - second.lowest(None, near)), delta=5e-3)
        self.assertAlmostEqual(t[0], 11.6456, delta=1e-3)
        self.assertLess(t[0], t[1])

    def test_best_fit_with_two_sided_correlated_systematics(self):
        """Oracle: the second likelihood. A descent from the init ends 0.76 above the minimum."""
        code, out = run("wald", CARDS["best_fit"])
        self.assertEqual(code, 0)
        hat, second = list(out["global_fit"]["theta"].values()), Second(CARDS["best_fit"])
        self.assertAlmostEqual(second(hat), second.lowest(None, [hat]), delta=1e-4)
        self.assertAlmostEqual(out["mu_hat"], 0.39423, delta=1e-4)

    def test_a_minimum_close_to_the_best_fit_is_found(self):
        """Oracle: the second likelihood. The next minimum is 0.004 higher and a third of a width away, but its sigma is 4 % larger."""
        code, out = run("wald", CARDS["close"])
        self.assertEqual(code, 0)
        hat, second = list(out["global_fit"]["theta"].values()), Second(CARDS["close"])
        self.assertAlmostEqual(second(hat), second.lowest(None, [hat]), delta=1e-4)
        self.assertAlmostEqual(out["mu_hat"], 0.138864, delta=1e-5)
        self.assertAlmostEqual(out["sigma"], 0.02621, delta=3e-5)

    def test_breakdown_uses_the_starts_of_the_interval_tools(self):
        """The minimum at 0.0100 +- 0.0008, and not the one 48 above it."""
        import uncertainty_breakdown as ub
        engine = ub.Engine(ms.from_document(CARDS["breakdown"]))
        fit = engine.fit()
        self.assertTrue(fit.ok)
        self.assertAlmostEqual(fit.x[0], 0.0100, delta=1e-4)
        model = ms.from_document(CARDS["close"])
        self.assertAlmostEqual(ub.Engine(model).fit().nll, iv.Problem(model).fit(None).nll, places=9)
        width = engine.profile_width(fit.x, fit.nll, {}, 0.0008)
        self.assertAlmostEqual(width["up"], 0.00085, delta=2e-5)
        self.assertAlmostEqual(width["down"], 0.00078, delta=2e-5)
        self.assertAlmostEqual(fit.nll, engine.prob.fit(None, None).nll, places=6)

    def test_an_oscillation_interval_repeats_from_a_lower_conditional_fit(self):
        """Truth: dm2 0.9. The fit from the given start stops at the bound 3.2, where -ln L is 1,915 higher."""
        import oscillation_stats
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            path.write_text(json.dumps(CARDS["oscillation"]), encoding="utf-8")
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = oscillation_stats.main(["interval", "--input", str(path), "--cl", "0.6827", "--poi-range", "0.002", "0.004",
                                               "--points", "3", "--toys", "5", "--seed", "4", "--ensemble", "conditional-fixed-aux"])
        self.assertEqual(code, 0, buffer.getvalue()[-300:])
        theta = json.loads(buffer.getvalue())["global_fit"]["theta"]
        self.assertAlmostEqual(theta["dm2"], 0.9056, delta=1e-3)
        self.assertAlmostEqual(theta["sin2_2theta"], 0.00304, delta=1e-5)


    def test_toys_start_from_the_minima_of_the_data(self):
        """Oracle: the second likelihood on three generated data sets, from the starts of the data's minima. A fit from the init and from
        the best fit of the data only gave t 1.254, 0.457 and 0.485."""
        cards = CARDS["toys"]
        problem = iv.Problem(ms.from_document(cards["document"]))
        best = problem.fit(None)
        known = [x for _, x in problem.several[None]]
        self.assertGreater(len(known), 1)
        for block, expected in zip(cards["sets"], cards["t"]):
            second = Second(cards["document"])
            toy = second.on(list(block["observed"]), dict(zip(second.width, block["aux"])))
            t = 2.0 * (toy.lowest(cards["mu"], [*known, best.x]) - toy.lowest(None, [*known, best.x]))
            self.assertAlmostEqual(t, expected, delta=2e-3)
            self.assertAlmostEqual(iv._stat_on(problem, block, cards["mu"], "two-sided"), t, delta=2e-3)

    def test_a_refused_fit_far_from_the_limit_does_not_refuse_the_limits(self):
        """The fit at mu 1370 stops at a saddle. Oracle: q of the second likelihood at the median. A limit near a refused fit does not stand."""
        code, out = run("cls", CARDS["refused"], "--cl", "0.6827")
        self.assertEqual(code, 0, out)
        at, second, median = list(out["detail"]["asimov_at"]), Second(CARDS["refused"]), out["expected"]["median"]
        asimov = second.on(second.counts(at), {n: at[second.names.index(n)] for n in second.width})
        self.assertAlmostEqual(math.sqrt(2.0 * asimov.lowest(median, [at])), statistics.NormalDist().inv_cdf(1.0 - 0.3173 / 2.0), delta=5e-3)
        profile = iv.Problem.profile

        def refused(problem, dataset, mu, glob, start=None):
            fit = profile(problem, dataset, mu, glob, start)
            if abs(mu / median - 1.0) < 0.01:
                fit.ok = False
            return fit
        with mock.patch.object(iv.Problem, "profile", refused):
            self.assertNotEqual(run("cls", CARDS["refused"], "--cl", "0.6827")[0], 0)

    def test_a_free_mass_splitting_is_scanned(self):
        """Oracle: the best of a grid in the mass splitting and the amplitude, 120 x 50 points, refined. The old fit gave 2.355."""
        import oscillation_stats as osc
        exp = osc.parse_experiment(CARDS["splitting"])
        model = osc.build_model(exp)
        problem = osc.OscProblem(model, exp, "sin2_2theta")
        fit = problem.fit(None)
        grid = min((model.nll([0.02 * a, 0.1 + 3.1 * d / 120, 1.0]), 0.02 * a, 0.1 + 3.1 * d / 120) for a in range(1, 51) for d in range(121))
        best = optimize.minimize(lambda z: min(model.nll(list(z)), 1e12), [*grid[1:], 1.0], method="Nelder-Mead", options={"xatol": 1e-7, "fatol": 1e-10})
        self.assertAlmostEqual(fit.nll, best.fun, delta=1e-5)
        self.assertAlmostEqual(fit.x[1], 2.70028, delta=1e-3)
        self.assertEqual([w[:51] for w in problem.minima_warnings()], ["several-minima-possible: nothing constrains dm2, in"])


class Invariants(unittest.TestCase):
    def test_negative_control_one_start_gives_the_higher_minimum(self):
        """The fits as they were, from one start: q0 183.22 instead of 167.52 and the limit 2.0753 instead of 2.0371, status ok."""
        from core.stats import likelihood_limits as ll
        with mock.patch.object(ll._ShapeModel, "_others", lambda *_a, **_k: []), mock.patch.object(ll, "KNOWN_STARTS", 0):
            q0, limit = ll.shape_significance(CARDS["templates"], 0, 1), ll.shape_limit(CARDS["templates"], 0.95, 0, 1)
        self.assertEqual((q0["status"], limit["status"]), ("ok", "ok"))
        self.assertAlmostEqual(q0["q0_observed"], 183.221, places=2)
        self.assertAlmostEqual(limit["asymptotic_observed_upper_limit"], 2.0753, places=3)

    def test_shape_results_do_not_depend_on_the_order_of_the_nuisances(self):
        """Nor on which template is called up."""
        from core.stats import likelihood_limits as ll
        doc = CARDS["templates"]
        turned = json.loads(json.dumps(doc))
        turned["nuisances"].reverse()
        for d in turned["nuisances"]:
            for a, b in (("up", "down"), ("hi", "lo")):
                if a in d:
                    d[a], d[b] = d[b], d[a]
        results = [(ll.shape_significance(d, 0, 1)["q0_observed"], ll.shape_limit(d, 0.95, 0, 1)["asymptotic_observed_upper_limit"]) for d in (doc, turned)]
        self.assertAlmostEqual(results[0][0], results[1][0], delta=1e-4)
        self.assertAlmostEqual(results[0][1], results[1][1], delta=1e-5)

    def test_intervals_are_nested(self):
        """The 68 % interval lies inside the 95 % one, for systematics on one side."""
        rng, seen = random.Random(20261228), 0
        for _ in range(12):
            model = ms.from_document(random_card(rng))
            got = []
            for cl in (0.6827, 0.95):
                prob = iv.Problem(model)
                best = prob.fit(None, None)
                if best.ok:
                    got.append(iv.profile_interval(prob, best, cl, "unified", 0.05))
            if len(got) == 2 and all(q[k] is not None for q in got for k in ("lower", "upper")):
                seen += 1
                self.assertLess(got[1]["lower"], got[0]["lower"])
                self.assertGreater(got[1]["upper"], got[0]["upper"])
        self.assertGreaterEqual(seen, 10)

    def test_expansion_is_the_objective(self):
        """The objective is half the squared residuals, and the rows are their derivatives (central differences)."""
        rng = random.Random(5)
        for name in ("lrt", "breakdown", "profile"):
            model = ms.from_document(CARDS[name])
            expand = model.expansion()
            x = [v * 1.1 + 0.07 + 0.2 * rng.random() for v in model.init()]
            fx, rows, res = expand(x)
            self.assertAlmostEqual(fx, model.objective(x), delta=1e-9 * fx)
            self.assertAlmostEqual(0.5 * math.fsum(r * r for r in res), fx, delta=1e-9 * fx)
            for i in range(len(x)):
                up, down = list(x), list(x)
                up[i], down[i] = x[i] + 1e-5, x[i] - 1e-5
                slope = (model.objective(up) - model.objective(down)) / 2e-5
                self.assertAlmostEqual(math.fsum(r[i] * q for r, q in zip(rows, res)), slope, delta=1e-5 * max(1.0, abs(slope)))

    def test_a_fit_never_ends_above_its_start(self):
        """A search that reports an end above its start is not believed; the fit goes on from the start."""
        def f(x):
            return 0.5 * (x[0] - 1.0) ** 2
        with mock.patch.object(iv, "_active_set_fit", lambda *a, **k: iv.Fit([4.0], f([4.0]), True)):
            for start in (1.0, 1.5, 0.0):
                got = iv._bounded_fit(f, [start], [0], [None], [None])
                self.assertTrue(got.ok)
                self.assertAlmostEqual(got.x[0], 1.0, places=5)

    def test_a_search_that_ends_in_a_higher_minimum_is_not_believed(self):
        """Two true minima; the search leaves the lower one, where it started, for the other."""
        def f(x):
            return 5.0 * (x[0] ** 2 - 1.0) ** 2 + x[0]
        ends = [-1.0, 1.0]                       # Newton's method on f' = 20 x^3 - 20 x + 1
        for _ in range(20):
            ends = [x - (20.0 * x ** 3 - 20.0 * x + 1.0) / (60.0 * x ** 2 - 20.0) for x in ends]
        low, high = ends
        with mock.patch.object(iv, "_active_set_fit", lambda *a, **k: iv.Fit([high], f([high]), True)):
            got = iv._bounded_fit(f, [-1.0], [0], [None], [None])
        self.assertTrue(got.ok)
        self.assertAlmostEqual(got.x[0], low, places=5)

    def test_a_refused_start_that_ends_lower_refuses_the_fit(self):
        def fake(_f, x0, *_rest):
            return iv.Fit([1.0], 5.0, True) if x0[0] > 0 else iv.Fit([-1.0], low, False, ["max_iterations"])
        for low, ok in ((1.0, False), (5.0, True), (9.0, True), (math.inf, True)):
            with mock.patch.object(iv, "_bounded_fit", fake):
                found = iv._Lowest(None, [0], [None], [None])
                found.attempt([1.0])
                found.attempt([-1.0])
            self.assertEqual(found.result().ok, ok, low)
        import oscillation_stats as osc
        rows = [{"name": "dm31", "role": "poi", "init": 1.0}]
        low, model = 1.0, ms.from_callable(lambda x: x[0] ** 2, rows)
        with mock.patch.object(iv, "_bounded_fit", fake):
            got = osc.multistart_fit(model, mock.Mock(names=["x"]), None, [0], [1.0], [[-1.0]])
        self.assertFalse(got.ok)


class Warned(unittest.TestCase):
    def test_the_texts_of_the_warnings_are_complete(self):
        """Every text about other minima is final: its placeholders are filled and no reminder of the author is left."""
        texts = [w for rate in (iv.FIT_RATE, iv.CLS_RATE) for several in (True, False)
                 for w in iv.minima_messages(several, ("t",), ("dm2",), True, rate)]
        self.assertEqual(len(texts), 2 * (1 + 3))
        guide = (PLUGIN / "skills" / "hep-statistics" / "references" / "core-stats-commands.md").read_text(encoding="utf-8")
        for text in (*texts, guide):
            self.assertNotRegex(text, r"TO COME|RATE-|TODO|\{\}")
        for rate in (iv.FIT_RATE, iv.CLS_RATE, iv.TEMPLATE_RATE.format(1)):          # an upper limit: no warning promises a rate of zero
            self.assertRegex(rate, r"fewer than [\d.]+ % of the accepted results")
        self.assertNotRegex(" ".join((*texts, guide)), r"(none|\b0) of [\d,{]+")

    def test_two_equal_minima_are_reported(self):
        """The same template for up and down: t and -t fit the excess equally well."""
        code, out = run("wald", one_bin(1.05, 1.05, (10500, 10500)))
        self.assertEqual(code, 0)
        self.assertEqual(len(out["several_minima"]["global_fit"]), 2)
        self.assertAlmostEqual(out["several_minima"]["global_fit"][1]["delta_nll"], 0.0, places=6)
        self.assertTrue(any(w.startswith("several-minima:") for w in out["warnings"]))

    def test_a_systematic_on_one_side_with_one_minimum_seen_says_that_others_are_possible(self):
        code, out = run("wald", one_bin(1.05, 1.02, (9000, 10000)))
        self.assertEqual(code, 0)
        self.assertNotIn("several_minima", out)
        self.assertEqual(sum(w.startswith("several-minima-possible: the up and down variations of t ") for w in out["warnings"]), 1)

    def test_minima_of_the_asimov_data_alone_are_reported(self):
        problem = iv.Problem(ms.from_document(one_bin(1.05, 0.95, (9000, 10000))))
        problem.asimov = problem.on(iv.asimov_dataset(problem.model, problem.model.init()))
        self.assertEqual((problem.minima_warnings(), problem.several_minima()), ([], None))
        problem.asimov.several[2.0] = [(0.0, [2.0, 0.0]), (0.5, [2.0, 1.0])]
        self.assertTrue(problem.minima_warnings()[0].startswith("several-minima:"))
        self.assertEqual(problem.several_minima()["asimov_data_set"], {"conditional_fits": {"number": 1, "from": 2.0, "to": 2.0}})

    def test_a_systematic_with_no_effect_downwards_is_on_one_side(self):
        """A down factor of exactly 1; a factor of 1 on both sides moves nothing."""
        for hi, lo, sides in ((1.05, 1.0, ("t",)), (1.0, 0.95, ("t",)), (1.05, 1.02, ("t",)), (1.0, 1.0, ()), (1.05, 0.95, ())):
            self.assertEqual(ms.from_document(one_bin(hi, lo, (9000, 10000))).same_side, sides, (hi, lo))
        from core.stats import likelihood_limits as ll
        doc = {"bins": [{"n": 100, "b": 100.0, "s": 10.0}, {"n": 90, "b": 90.0, "s": 5.0}],
               "nuisances": [{"name": "one", "kind": "background_shape", "interpolation": "code0", "up": [105.0, 91.0], "down": [100.0, 89.0]},
                             {"name": "two", "kind": "background_shape", "interpolation": "code0", "up": [105.0, 90.0], "down": [95.0, 90.0]}]}
        self.assertEqual(ll._ShapeModel(*ll._load_shape(doc, asymptotic=True)).same_side, ("one",))

    def test_one_minimum_gives_no_warning(self):
        """Negative control: a two-sided systematic."""
        code, out = run("wald", one_bin(1.05, 0.95, (10500, 10500)))
        self.assertEqual(code, 0)
        self.assertNotIn("several_minima", out)
        self.assertFalse(any("several-minima" in w for w in out.get("warnings", [])))

    def test_normalizations_alone_need_no_search(self):
        """Expected counts linear in the parameters: one minimum, no further start."""
        from core.stats import minima
        doc = one_bin(1.05, 0.95, (10500, 10500))
        for sample in doc["samples"]:
            sample["modifiers"] = [m if m["type"] == "poi" else {"type": m["type"], "parameter": "t"} for m in sample["modifiers"]]
        doc["constraints"][0]["form"] = "poisson"
        doc["parameters"][1]["init"], doc["parameters"][1]["lower"] = 1.0, 0.0
        with mock.patch.object(minima, "search", side_effect=AssertionError("searched")):
            code, _ = run("profile", doc)
        self.assertEqual(code, 0)
        doc["samples"][1]["modifiers"].append({"type": "poi", "parameter": "mu"})     # a product: not linear
        with mock.patch.object(minima, "search", side_effect=AssertionError("searched")), self.assertRaises(AssertionError):
            run("wald", doc)


if __name__ == "__main__":
    unittest.main()
