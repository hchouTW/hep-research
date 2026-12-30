"""hep-statistics FUP5-DOM8: the global fit of resonance_search.py interference-test and interference-interval finds the
deepest of several separate minima in g (skills/hep-statistics/scripts/resonance_search.py, _BoundSearch.wells).

- oracle: an independent global scan (own Poisson likelihood; 20001 values of g, the lowest ones refined by golden
  section), on data generated on both sides of an excluded interval and in models with two minima in one interval;
- the case found in 0.84.0: data of g = 4.5 gave g_hat = 0.657 and an accepted branch at 0.625, exit 0;
- negative: when the fit of a deeper minimum does not converge, the result fails and is not the shallower minimum."""
import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

import resonance_search as rs  # noqa: E402

FAR = [102, 111, 126, 127, 86, 29, 18, 51, 83, 97]      # the expected counts of case J at g = 4.5, rounded
ENS = ["--ensemble", "conditional-fluctuated-aux"]


def case_j(mirror=False, **kw):
    s = [20.0 * math.exp(-0.5 * ((k - 4.5) / 1.5) ** 2) for k in range(10)]
    i = [-5.0 * x * (1.0 + 0.6 * (k - 4.5) / 4.5) for k, x in enumerate(s)]
    return {"background": [100.0] * 10, "observed": FAR, "signal": s, "interference": [-x for x in i] if mirror else i,
            "g_range": [-5.0, 2.0] if mirror else [-2.0, 5.0], **kw}


def tilted(r, slope, b=100.0, **kw):
    """Models of the independent review: S as in case J, scaled with b; I = r S (1 + slope (k - 4.5) / 4.5)."""
    s = [0.2 * b * math.exp(-0.5 * ((k - 4.5) / 1.5) ** 2) for k in range(10)]
    return {"background": [b] * 10, "observed": [int(b)] * 10, "signal": s, "g_range": [-2.0, 5.0],
            "interference": [r * x * (1.0 + slope * (k - 4.5) / 4.5) for k, x in enumerate(s)], **kw}


TF0 = tilted(-5.104233194965454, 0.4103514221799767, observed=[111, 108, 95, 84, 31, 1, 13, 60, 87, 106])
TF1 = tilted(-5.7880094094829175, 0.11634710264194255, observed=[113, 93, 94, 55, 14, 0, 24, 62, 85, 87])

SECOND_REVIEW = {
    "jump": {"background": [14838.107811106993, 1291.4162738867, 4616.635983177776, 832.336570703234,
        5553.995800786585, 1159.3534498618667], "observed": [7146, 5797, 1, 3907, 11058, 10990], "signal":
        [3945.015279297068, 407.5049874219367, 1013.5584522299624, 247.99258009431904, 961.7930386205087,
        281.18848637956194], "interference": [14667.293829555985, -243.76576852263196, 4617.160808762781,
        -219.4286968800172, 1199.4569199370728, -2331.373139667203], "g_range": [-4.0, 4.0]},
    "w8": {"background": [1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0],
        "observed": [1041, 1103, 1299, 1363, 796, 102, 1, 400, 796, 930], "signal": [2.2217993076484612,
        13.14570572330609, 49.87044175545923, 121.30613194252669, 189.1918937813531, 189.1918937813531,
        121.30613194252669, 49.87044175545923, 13.14570572330609, 2.2217993076484612], "interference":
        [-5.904129618915998, -43.984492136609354, -201.2011920070341, -572.9330739319036, -1023.829266831488,
        -1154.0986490026967, -823.5115931151006, -372.8943736292064, -107.34545597003293, -19.67264663081556],
        "g_range": [-8.0, 8.0]},
    "w823_5": {"background": [100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0], "observed":
        [90, 75, 35, 1, 45, 139, 178, 171, 120, 125], "signal": [0.22217993076484613, 1.314570572330609,
        4.987044175545924, 12.130613194252668, 18.919189378135307, 18.919189378135307, 12.130613194252668,
        4.987044175545924, 1.314570572330609, 0.22217993076484613], "interference": [-2.2104157426415907,
        -11.903483952316783, -40.70080321863119, -88.16019946221509, -120.58810681160375, -103.67949498823617,
        -55.635788572060655, -18.415494787884032, -3.6794030181970645, -0.4232996478429451], "g_range": [-50.0,
        50.0]}}

COMPARED = [
    {"background": [1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0], "signal":
        [2.22179931, 13.1457057, 49.8704418, 121.306132, 189.191894, 189.191894, 121.306132, 49.8704418, 13.1457057,
        2.22179931], "interference": [-17.868548, -97.676907, -340.030591, -752.853768, -1058.37371, -942.579002,
        -530.117872, -187.414818, -41.3561934, -5.62989729], "g_range": [-30.0, 30.0], "observed": [949, 817, 451,
        34, 1, 537, 1010, 1106, 1041, 999]},
    {"background": [1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0, 1000.0], "signal":
        [2.22179931, 13.1457057, 49.8704418, 121.306132, 189.191894, 189.191894, 121.306132, 49.8704418, 13.1457057,
        2.22179931], "interference": [-4.16963197, -32.3123498, -151.573212, -439.208713, -794.98203, -904.963831,
        -650.763235, -296.527652, -85.8057555, -15.7939006], "g_range": [-20.0, 20.0], "observed": [1010, 989, 963,
        784, 304, 1, 139, 582, 866, 928]},
    {"background": [260451.03, 12920.6187, 699126.033, 943465.443, 10031.2031, 19935.9093], "signal": [52684.2014,
        3290.91357, 103758.911, 331055.022, 3898.99548, 2422.55162], "interference": [-489446.4, -12394.3012,
        -437063.486, 472703.94, -4540.4225, 5388.69929], "g_range": [-4.0, 4.0], "observed": [333, 6985, 485395,
        1317300, 8831, 23454]},
    {"background": [2783.22451, 18732.16, 441050.924, 59609.8013, 4994.04763, 708965.577], "signal": [465.514874,
        4410.3536, 128150.898, 20272.8871, 1403.96369, 207658.223], "interference": [821.530294, 3614.633,
        697200.76, 28512.8221, 5858.27414, 1418342.89], "g_range": [-4.0, 4.0], "observed": [2554, 18239, 100620,
        50338, 2271, 1596]},
    {"background": [724927.612, 79479.7355, 1690.35408, 6593.27824, 583647.816, 42562.0266], "signal": [235103.303,
        18489.5203, 79.6399807, 2600.84331, 13090.1778, 11897.1452], "interference": [1120708.87, -52533.2936,
        1338.32225, 2703.40544, 87537.1054, -4340.41563], "g_range": [-4.0, 4.0], "observed": [1564, 585142, 0,
        37279, 443093, 250112]},
    {"background": [125.8454477, 251546.3338, 3354.773719, 44475.19464, 937056.3097, 9.85832113], "signal":
        [29.04983844, 136293.0999, 107.50157, 25093.50094, 450965.8187, 1.49234124], "interference": [-4.043526042,
        -13948.83164, -21.96101973, -3466.583335, -57455.42759, -0.2440251769], "g_range": [-45.31775663,
        45.31775663], "observed": [131, 251488, 3428, 44622, 934971, 9]},
    {"background": [4.611065134, 3645.779333, 8992.17802, 17541.09599, 673111.5187], "signal": [2.047925874,
        1355.479956, 2880.12465, 3279.207432, 282092.0371], "interference": [0.8850958327, 704.4416163, 1406.302213,
        1390.927146, 126624.6295], "g_range": [-94.92334877, 94.92334877], "observed": [4, 3586, 8851, 17440,
        667866]}]
VALLEY = {"background": [5959.31537], "signal": [3015.229314], "interference": [-1315.024499], "observed": [154311],
    "g_range": [-1.469561084, 7.280464793], "nuisances": [{"name": "n0", "width": 0.3, "applies_to": "signal"}]}

PULLED = {"background": [696.2966842, 1700.330082, 1512.349676, 15586.13122, 5071.244836, 23632.90939], "signal":
    [243.5281106, 208.3989674, 587.5147596, 5597.621137, 1255.110427, 7535.659656], "interference": [-397.3945229,
    1370.064415, -152.8125572, -14166.5585, -3231.994647, -13255.85536], "g_range": [-4.0, 4.0], "observed": [6183,
    0, 11251, 160612, 38111, 196165], "nuisances": [{"name": "n0", "width": 0.02, "applies_to": "signal"}]}
STEEP = {"background": [2.447434212, 22592.73892, 19.17659241, 907.8422315, 2452.26912, 30.3609778, 26.96374132],
    "signal": [0.0, 8967.918637, 4.532691463, 71.26420865, 0.0, 3.084308504, 8.381873482], "interference":
    [-0.7237526265, -2355.256941, 8.553678525, -577.887289, 1021.439119, -18.49462429, 10.09904169], "g_range":
    [-5.826820417, 12.01263211], "observed": [6, 79889, 25, 2724, 0, 79, 54], "nuisances": [{"name": "n0", "width":
    0.05, "applies_to": "background"}, {"name": "n1", "width": 0.01, "applies_to": "signal"}]}


def call(args, doc):
    with tempfile.TemporaryDirectory() as work_dir:
        p = Path(work_dir) / "in.json"
        p.write_text(json.dumps(doc))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rs.main([*args, "--input", str(p)])
    return code, json.loads(buf.getvalue())


def problem(doc):
    spec = rs.load_interference(doc, False)
    return rs._bind(spec, spec["points"][0], None)[2]


def nll(doc, n, g):
    """-ln L without constants on an array of g; +inf where an expected count is negative."""
    b, s, i = (np.array(doc[k]) for k in ("background", "signal", "interference"))
    g = np.atleast_1d(np.asarray(g, float))[:, None]
    nu = b + g * g * s + g * i
    with np.errstate(divide="ignore", invalid="ignore"):
        logs = np.where(np.array(n) > 0, np.array(n) * np.log(np.maximum(nu, 0.0)), 0.0)
    return np.where((nu < 0.0).any(1), np.inf, (nu - logs).sum(1))


def scan(doc, n):
    """(g, -ln L) of the global minimum: golden section around the 12 lowest local minima of a dense grid."""
    grid = np.linspace(*doc["g_range"], 20001)
    v = np.pad(nll(doc, n, grid), 1, constant_values=np.inf)
    low = [k for k in np.argsort(v[1:-1]) if v[k + 1] <= v[k] and v[k + 1] <= v[k + 2] and v[k + 1] < np.inf][:12]
    out = []
    for k in low:
        a, c = grid[max(k - 1, 0)], grid[min(k + 1, len(grid) - 1)]
        for _ in range(60):
            x, y = c - 0.618034 * (c - a), a + 0.618034 * (c - a)
            fx, fy = nll(doc, n, [x, y])
            a, c = (a, y) if fx < fy or fy == np.inf else (x, c)
        out += [(float(nll(doc, n, q)[0]), float(q)) for q in (0.5 * (a + c), grid[k])]
    best = min(out)
    return best[1], best[0]


class FarMinimum(unittest.TestCase):
    def test_interval_of_data_beyond_the_excluded_interval(self):
        for toys in (20, 60):
            code, out = call(["interference-interval", "--construction", "fc", "--toys", str(toys), "--seed", "5",
                              *ENS], case_j())
            self.assertEqual((code, out["status"], out["failed_toys"]), (0, "ok", 0))
            self.assertAlmostEqual(out["g_hat"], scan(case_j(), FAR)[0], delta=1e-4)
            self.assertAlmostEqual(out["g_hat"], 4.499, delta=1e-3)
            self.assertTrue(out["allowed_branches"])
            self.assertTrue(all(a > 4.3 for a, _c in out["allowed_branches"]), out["allowed_branches"])

    def test_against_scipy_global_search(self):
        """scipy.stats.poisson, scipy.optimize.brute (4001 values of g) and minimize_scalar around its result, on toys
        of g = 4.2 and 4.5 in case J, and of g = 1 for the near side."""
        from scipy import optimize, stats
        doc = case_j()
        b, s, i = (np.array(doc[k]) for k in ("background", "signal", "interference"))
        prob = problem(doc)
        rng = np.random.default_rng(31)
        for g0 in (1.0, 4.2, 4.5, 4.5):
            n = rng.poisson(b + g0 * g0 * s + g0 * i)

            def f(x, n=n):
                nu = b + x[0] ** 2 * s + x[0] * i
                return math.inf if nu.min() < 0.0 or not -2.0 <= x[0] <= 5.0 else -stats.poisson.logpmf(n, nu).sum()
            x0 = float(np.ravel(optimize.brute(f, [(-2.0, 5.0)], Ns=4001, finish=None))[0])
            res = optimize.minimize_scalar(lambda g, f=f: f([g]), bounds=(x0 - 0.002, x0 + 0.002), method="bounded",
                                           options={"xatol": 1e-10})
            fit = prob.fit({"observed": [int(v) for v in n]})
            self.assertTrue(fit.ok, fit.reasons)
            self.assertAlmostEqual(fit.x[0], float(res.x), delta=1e-4)
            self.assertAlmostEqual(f(fit.x), float(res.fun), delta=1e-6)

    def test_every_stationary_point_from_sympy(self):
        """Oracle (symbolic): the likelihood is built from sympy.stats' Poisson densities; the numerator of its
        derivative is a polynomial in g with integer coefficients, and SymPy isolates every real root of it. The lowest
        of these stationary points with positive expected counts is the global minimum, with no start value and no
        grid (at an end of an allowed interval a bin with events has -ln L = infinity; the ends of g_range are
        compared too). First data set: exactly the expected counts of g = 9/2 (55, 91), so that the root is 9/2.
        g_hat to 1e-4 and q to 1e-5, as in the other tests; negative control: the shallower minimum gives another q."""
        try:
            import sympy as sp
            from sympy.stats import Poisson, density
        except ImportError:
            self.skipTest("SymPy is not installed")
        g = sp.Symbol("g", real=True)
        b, s, i, ends = (100, 100), (20, 20), (-100, -92), (-2, 5)
        nu = [y + x * g + z * g ** 2 for y, x, z in zip(b, i, s)]
        rate = sp.Symbol("rate", positive=True)
        for n in ((55, 91), (63, 84), (48, 99), (55, 59)):
            terms = [-sp.expand_log(sp.log(density(Poisson("N", rate))(k)), force=True) for k in n]
            nll = sum(v.subs(rate, m) for v, m in zip(terms, nu))
            slope = sp.Poly(sp.numer(sp.together(sp.diff(nll, g))), g)
            points = [r for r in sp.real_roots(slope) if ends[0] < r < ends[1]] + [sp.Integer(e) for e in ends]
            points = [r for r in points if all(sp.N(m.subs(g, r), 30) > 0 for m in nu)]
            value = {r: sp.N(nll.subs(g, r), 30) for r in points}
            low = min(points, key=value.get)
            if n == (55, 91):
                self.assertEqual(low, sp.Rational(9, 2))
            minima = [r for r in points if r not in ends and sp.N(sp.diff(nll, g, 2).subs(g, r), 30) > 0]
            self.assertEqual(len(minima), 2)                      # one on each side of the excluded interval
            q0 = sp.N(nll.subs(g, 0), 30)
            doc = {"background": list(b), "signal": list(s), "interference": list(i), "observed": list(n),
                   "g_range": list(ends)}
            code, out = call(["interference-test", "--toys", "5", "--seed", "5", *ENS], doc)
            with self.subTest(n=n):
                self.assertIn(code, (0, 3), out)
                self.assertAlmostEqual(out["points"][0]["g_hat"], float(low), delta=1e-4)
                self.assertAlmostEqual(out["points"][0]["q"], float(2 * (q0 - value[low])), delta=1e-5)
                for r in minima:
                    if r != low:
                        self.assertGreater(abs(out["points"][0]["q"] - float(2 * (q0 - value[r]))), 0.1)

    def test_mirrored_case(self):
        """g -> -g with I -> -I: the far interval is at negative g; every number mirrors."""
        for how in ("fc", "cls"):
            args = ["interference-interval", "--construction", how, "--toys", "20", "--seed", "5", "--points", "15",
                    *ENS]
            _c, out = call(args, case_j(mirror=True))
            self.assertAlmostEqual(out["g_hat"], -4.499, delta=1e-3)
            self.assertEqual(out["failed_toys"], 0)
            self.assertFalse(any(r["accepted"] for r in out["rows"] if -1.3 < r["g"]), out["rows"])

    def test_moving_bound(self):
        """A 10% background nuisance: the far minimum is found at any auxiliary value; the reference is the likelihood
        at the generated point."""
        doc = case_j(nuisances=[{"name": "k", "width": 0.1, "applies_to": "background"}])
        prob = problem(doc)
        for aux in (0.0, 0.8, -0.8):
            ds = {"observed": FAR, "aux": [aux]}
            fit = prob.fit(ds)
            self.assertTrue(fit.ok, fit.reasons)
            self.assertLessEqual(fit.nll, prob.nll_fn(ds)([4.499, 0.0]) + 1e-9)
            self.assertGreater(fit.x[0], 4.0)
        code, out = call(["interference-interval", "--construction", "fc", "--toys", "20", "--seed", "5", "--points",
                          "15", *ENS], doc)
        self.assertEqual((code, out["failed_toys"]), (0, 0))
        self.assertGreater(out["g_hat"], 4.4)
        self.assertFalse(any(r["accepted"] for r in out["rows"] if r["g"] < 1.3), out["rows"])

    def test_interference_test_uses_the_deepest_minimum(self):
        code, out = call(["interference-test", "--toys", "30", "--seed", "5", *ENS], case_j())
        self.assertEqual(code, 0)
        g, low = scan(case_j(), FAR)
        self.assertAlmostEqual(out["points"][0]["g_hat"], g, delta=1e-4)
        self.assertAlmostEqual(out["points"][0]["q"], 2.0 * (float(nll(case_j(), FAR, 0.0)[0]) - low), delta=1e-5)

    def test_independent_scan_on_both_sides(self):
        """No fit reported ok lies above the global minimum: case J and random models, data from every allowed
        interval; a third of the models have no excluded interval (several minima in one interval)."""
        rng = np.random.default_rng(20)
        models = [case_j(), case_j(mirror=True)]
        while len(models) < 60:
            nb = int(rng.integers(2, 7))
            b = 10.0 ** rng.uniform(0.5, 2.5, nb)
            models.append({"background": b.tolist(), "signal": (b * rng.uniform(0.0, 0.3, nb)).tolist(), "interference":
                           (b * rng.normal(0.0, 0.8 if len(models) % 3 else 0.25, nb)).tolist(),
                           "observed": [1] * nb, "g_range": [-5.0, 5.0]})
        far = fits = 0
        for doc in models:
            prob = problem(doc)
            cut = rs._excluded(doc["background"], doc["signal"], doc["interference"], *doc["g_range"])
            ends = [doc["g_range"][0], *[e for q in cut for e in q], doc["g_range"][1]]
            for a, c in zip(ends[::2], ends[1::2]):
                g = float(rng.uniform(a, c))
                nu = [y + g * g * s + g * i for y, s, i in zip(doc["background"], doc["signal"], doc["interference"])]
                n = [int(v) for v in rng.poisson(np.maximum(nu, 0.0))]
                fit = prob.fit({"observed": n})
                self.assertTrue(fit.ok, (fit.reasons, doc, n))
                g_low, low = scan(doc, n)
                here = float(nll(doc, n, fit.x[0])[0])
                self.assertLess(here - low, 1e-4, (fit.x, g_low, doc, n))
                fits += 1
                far += not a <= 0.0 <= c
        self.assertGreater(far, 20)
        self.assertGreater(fits, 80)

    def test_two_minima_in_one_interval(self):
        """No excluded interval; one bin has its minimum on each side of -i / (2 s), away from every other start."""
        doc = {"background": [100.0, 100.0], "signal": [20.0, 0.0], "interference": [-85.0, 2.0], "observed": [1, 1],
               "g_range": [-1.0, 5.5]}
        self.assertEqual(rs._excluded(doc["background"], doc["signal"], doc["interference"], -1.0, 5.5), [])
        for n in ([60, 101], [60, 125], [100, 80], [100, 130]):
            fit = problem(doc).fit({"observed": n})
            self.assertTrue(fit.ok, fit.reasons)
            g, low = scan(doc, n)
            self.assertLess(float(nll(doc, n, fit.x[0])[0]) - low, 1e-6, (n, fit.x, g))

    def test_toys_beside_the_bound_of_a_far_interval(self):
        """Review model tf1, allowed again above g = 4.7501: toys of three g next to that bound. Every fit and t_g is
        good and t_g agrees with the independent scan. Before, 1463, 720 and 6 of 1500 toys failed: the refit slid to
        the end of g_range, or no search was made because no bin was empty."""
        far = rs._excluded(TF1["background"], TF1["signal"], TF1["interference"], -2.0, 5.0)[-1][1]
        prob = problem(TF1)
        b, s, i = (np.array(TF1[k]) for k in ("background", "signal", "interference"))
        rng = np.random.default_rng(41)
        for g in (far + 1e-4, far + 0.01, 4.825):
            for _ in range(50):
                n = [int(v) for v in rng.poisson(b + g * g * s + g * i)]
                fit = prob.fit({"observed": n})
                self.assertTrue(fit.ok, (g, n, fit.reasons))
                t, _glob, cond = prob.t_stat({"observed": n}, g, fit)
                self.assertTrue(cond.ok and math.isfinite(t), (g, n))
                want = 2.0 * (float(nll(TF1, n, g)[0]) - scan(TF1, n)[1])
                self.assertAlmostEqual(t, want, delta=2.5e-4, msg=(g, n))

    def test_review_data_sets(self):
        """tf1: exit 1 before ("the fit on the data failed at mu = 4.825"); tf0: no empty bin, a fit stalled beside the
        bound; J43 (Asimov data of g = 4.3): q of interference-test was 174.1."""
        for doc in (TF0, TF1):
            code, out = call(["interference-interval", "--construction", "fc", "--toys", "10", "--seed", "1", *ENS],
                             doc)
            self.assertEqual((code, out["failed_toys"]), (0, 0), out)
            self.assertAlmostEqual(out["g_hat"], scan(doc, doc["observed"])[0], delta=1e-4)
        doc = case_j()
        doc["observed"] = [round(b + 4.3 ** 2 * s + 4.3 * i) for b, s, i in zip(doc["background"], doc["signal"],
                                                                                doc["interference"])]
        _code, out = call(["interference-test", "--toys", "5", "--seed", "1", *ENS], doc)
        self.assertAlmostEqual(out["points"][0]["q"], 291.6, delta=0.1)

    def test_an_interval_shorter_than_the_stall_tolerance(self):
        """The allowed interval beyond the bound is [4.9952, 5] or [4.9988, 5]: a stalled fit lies within STALL_TOL of
        both ends and was pinned at the wrong one."""
        for doc, n in ((tilted(-5.754391052908817, -0.46458235259779346, 5.0), [6, 5, 1, 0, 0, 5, 7, 1, 8, 9]),
                       (tilted(-5.80039146117586, -0.3968597994176492, 20.0), [16, 20, 13, 1, 0, 8, 24, 15, 24, 17])):
            fit = problem(doc).fit({"observed": n})
            self.assertTrue(fit.ok, fit.reasons)
            self.assertGreater(fit.x[0], 4.99)
            self.assertAlmostEqual(fit.nll - problem(doc).nll_fn({"observed": n})([0.0]),
                                   scan(doc, n)[1] - float(nll(doc, n, 0.0)[0]), delta=1e-4)

    def test_no_well_is_skipped_wrongly(self):
        """The search descends only from wells that no converged fit explains. Descending from every well and from the
        local minima of the coarser scan too gives the same minima."""
        rng = np.random.default_rng(43)
        nuis = [{"name": "k", "width": 0.1, "applies_to": "background"}]
        for doc, count in ((case_j(), 12), (TF1, 12), (tilted(-4.6, 0.3, 5.0), 12), (case_j(nuisances=nuis), 5)):
            prob, full = problem(doc), problem(doc)
            full.bound.explained = lambda *a: False
            one = full.bound.global_fit
            full.bound.global_fit = lambda f, d, seen, extra, _full, _g=one: _g(f, d, seen, extra, True)
            cut = rs._excluded(doc["background"], doc["signal"], doc["interference"], *doc["g_range"])
            for j in range(count):
                g = [cut[0][0] - 0.02, cut[-1][1] + 0.02, float(rng.uniform(-1.0, 1.0))][j % 3]
                nu = [b + g * g * s + g * i for b, s, i in zip(doc["background"], doc["signal"], doc["interference"])]
                ds = {"observed": [int(v) for v in rng.poisson(nu)], "aux": [float(rng.normal())] if
                      doc.get("nuisances") else []}
                a, c = prob.fit(ds), full.fit(ds)
                self.assertTrue(a.ok and c.ok, (a.reasons, c.reasons, ds))
                self.assertAlmostEqual(a.nll, c.nll, delta=1e-4, msg=ds)

    def test_a_deeper_minimum_that_does_not_converge_fails_the_fit(self):
        prob = problem(case_j())
        f = prob.nll_fn({"observed": FAR})
        cut = f([4.499]) + 20.0                     # every fit that comes near the far minimum reports a failure
        descend = prob.bound._descend

        def broken(*args, **kw):
            r = descend(*args, **kw)
            if r is not None and r.nll < cut:
                r.ok, r.reasons = False, ["stopped"]
            return r
        with mock.patch.object(prob.bound, "_descend", side_effect=broken):
            fit = prob.fit({"observed": FAR})
        self.assertFalse(fit.ok)

    def test_barrier_next_to_the_end_of_an_allowed_interval(self):
        """Inputs of the second review. An event in the bin that reaches 0 at the end of an allowed interval puts a
        barrier there and the minimum right beside it. The fit came back 9779, 1225 and 188 higher in -ln L, exit 0."""
        for name, g in (("jump", -3.0740317), ("w8", 5.2067339), ("w823_5", 5.8773235)):
            doc = SECOND_REVIEW[name]
            prob, n = problem(doc), doc["observed"]
            fit = prob.fit(None)
            self.assertTrue(fit.ok, (name, fit.reasons))
            self.assertAlmostEqual(fit.x[0], g, delta=1e-6, msg=name)
            low = scan(doc, n)[1]
            self.assertLess(float(nll(doc, n, [fit.x[0]])[0]) - low, 1e-4, name)
        code, out = call(["interference-interval", "--construction", "fc", "--toys", "10", "--seed", "3", "--points",
                          "81", *ENS], SECOND_REVIEW["w8"])
        self.assertEqual((code, out["failed_toys"]), (0, 0), out)
        self.assertAlmostEqual(out["g_hat"], 5.2067339, delta=1e-6)
        _code, out = call(["interference-test", "--toys", "5", "--seed", "3", *ENS], SECOND_REVIEW["w823_5"])
        self.assertAlmostEqual(out["points"][0]["q"], 399.6, delta=0.1)

    def test_no_result_above_an_evaluated_point(self):
        """The rule at the return of the free fit: when the search returns another minimum although -ln L was seen
        lower, the fit fails."""
        from core.stats import intervals as iv
        prob = problem(case_j())
        high = iv.Fit([0.6566], prob.nll_fn({"observed": FAR})([0.6566]), True)

        def search(f, _dataset, _seen, _given, _best):
            f([4.499])
            return high
        with mock.patch.object(prob.bound, "search", search):
            fit = prob.fit({"observed": FAR})
        self.assertEqual((fit.ok, fit.reasons), (False, ["lower_point_without_minimum"]))

    def test_wide_range_and_many_events(self):
        """Data sets of the random comparison that failed before: a well narrower than a scan step of a wide g_range
        (703 and 80 above the minimum), and 2e5 to 2e6 events, where the fit stopped 0.002 to 0.005 too early because
        the finite-difference steps of core/stats are fixed in g. In the last two g_hat is far from both ends of
        g_range in units of its error (4e-4 too high, and a failed fit, in a draft of this fix)."""
        for doc in COMPARED:
            n, (b, s, i) = np.array(doc["observed"]), (np.array(doc[k]) for k in ("background", "signal",
                                                                                 "interference"))
            fit = problem(doc).fit(None)
            self.assertTrue(fit.ok, fit.reasons)
            at = b + fit.x[0] ** 2 * s + fit.x[0] * i
            fine = fit.x[0] + np.concatenate([-np.logspace(-9, -1, 2000), np.logspace(-9, -1, 2000)])
            g = np.concatenate([np.linspace(*doc["g_range"], 200001), fine])
            nu = b + g[:, None] ** 2 * s + g[:, None] * i
            nu = nu[(nu > 0).all(1) & (g >= doc["g_range"][0]) & (g <= doc["g_range"][1])]
            change = ((nu - at) - n * np.log(nu / at)).sum(1)                 # -ln L relative to the fit
            self.assertGreater(change.min(), -1e-4, fit.x)

    def test_minimum_at_the_end_of_g_range_along_a_valley(self):
        """g and a signal nuisance are nearly interchangeable; the descents along that valley run into the end."""
        fit = problem(VALLEY).fit({"observed": VALLEY["observed"], "aux": [-0.8586054766]})
        self.assertTrue(fit.ok, fit.reasons)
        self.assertEqual(fit.x[0], VALLEY["g_range"][1])
        self.assertAlmostEqual(fit.x[1], -0.041358, delta=1e-5)

    def test_minimum_at_a_far_nuisance_value(self):
        """The best nuisance value (-11.5) lies beyond the first scan of it (+-8): a draft of this fix ended in the
        other valley (g = 4, nuisance 51.8), 4e4 higher. Compared with an own likelihood on a grid of g
        and the nuisance."""
        n, (b, s, i) = np.array(PULLED["observed"]), (np.array(PULLED[k]) for k in ("background", "signal",
                                                                                    "interference"))
        fit = problem(PULLED).fit({"observed": PULLED["observed"], "aux": [-0.2634998817]})
        self.assertTrue(fit.ok, fit.reasons)
        self.assertEqual(fit.x[0], -4.0)
        self.assertAlmostEqual(fit.x[1], -11.519477, delta=1e-4)

        def cost(g, t):
            f = np.where(t > 0, 1.02 ** t, 0.98 ** -t)                    # code 4 beyond +-1, exact there
            nu = b + (g[:, None] ** 2 * s + g[:, None] * i) * f[:, None]
            with np.errstate(divide="ignore", invalid="ignore"):
                v = (nu - np.where(n > 0, n * np.log(np.maximum(nu, 0.0)), 0.0)).sum(1)
            return np.where((nu >= 0).all(1), v + 0.5 * (t + 0.2634998817) ** 2, np.inf)
        g, t = (v.ravel() for v in np.meshgrid(np.linspace(-4, 4, 161), np.concatenate([np.linspace(-60, -1, 591),
                                                                                       np.linspace(1, 60, 591)])))
        at = cost(np.array([fit.x[0]]), np.array([fit.x[1]]))[0]
        self.assertGreater(cost(g, t).min(), at - 1e-4)

    def test_overflowing_trial_step(self):
        """Two nuisances: a trial step to a nuisance value whose response overflows ended in a traceback."""
        fit = problem(STEEP).fit({"observed": STEEP["observed"], "aux": [-1.7076558935749664, -0.7201838022808447]})
        self.assertTrue(fit.ok, fit.reasons)

    def test_grid_too_coarse_is_reported(self):
        """g_hat always belongs to the set; no grid value next to it is accepted. tf1: g_hat 4.75009, set empty. Mirror
        model: only the value near the other minimum is accepted, and the CLs limit has the wrong sign side."""
        mirror = {"background": [200.0] * 3, "signal": [60.0, 30.0, 10.0], "interference": [3.0, -1.0, 2.0],
                  "observed": [345, 269, 226], "g_range": [-2.0, 2.7]}
        seen = 0
        for doc, points in ((TF1, "41"), (mirror, "11")):
            for how in ("fc", "cls"):
                code, out = call(["interference-interval", "--construction", how, "--toys", "60", "--seed", "5",
                                  "--points", points, *ENS], doc)
                self.assertIn(code, (0, 3), out)
                text = [w for w in out["warnings"] if w.startswith("grid-too-coarse")]
                near = sorted(out["rows"], key=lambda r: abs(r["g"] - out["g_hat"]))[:2]
                self.assertEqual(len(text), 1, (how, points, near, out["allowed_branches"]))
                self.assertIn("always belongs to the allowed set", text[0])
                limit = (out.get("cls_limits") or {}).get("upper_g")
                self.assertEqual(limit is not None and limit < out["g_hat"], "wrong side" in text[0])
                seen += "wrong side" in text[0]
        self.assertGreater(seen, 0)
        code, out = call(["interference-interval", "--construction", "fc", "--toys", "20", "--seed", "5", *ENS],
                         case_j())
        self.assertFalse(any("grid-too-coarse" in w for w in out.get("warnings", [])), out.get("warnings"))

    def test_grid_too_coarse_beside_unresolved_values(self):
        """Next to a CLs value that the toys do not resolve the remedy is more toys, not only a finer grid."""
        def text(*accepted, limits=None):
            rows = [{"g": float(k), "accepted": x} for k, x in enumerate(accepted)]
            return rs._grid_warning(1.5, rows, [], limits)
        plain, = text(True, False, False, True)
        self.assertIn("use more --points", plain)
        self.assertNotIn("--toys", plain)
        for accepted, at in (((True, None, False), "g = 1. The"), ((True, None, None), "g = 1, 2. The")):
            lost, = text(*accepted)
            self.assertTrue(lost.startswith("grid-too-coarse"))
            self.assertIn("use more --toys", lost)
            self.assertIn(at, lost)
        self.assertEqual(text(True, None, True), [])                    # the condition of the warning is unchanged
        self.assertIn("--toys", text(True, None, True, limits={"upper_g": 1.2})[0])

    def test_count_warning(self):
        doc = {"background": [2e7, 1e7], "observed": [20000000, 10000000], "signal": [1e6, 0.0],
               "interference": [1e6, -1e6], "g_range": [-1.0, 1.0]}
        _code, out = call(["interference-test", "--toys", "2", "--seed", "1", *ENS], doc)
        self.assertTrue(any(w.startswith("event-count-unchecked") for w in out["warnings"]), out)
        _code, out = call(["interference-test", "--toys", "2", "--seed", "1", *ENS], case_j())
        self.assertFalse(any("event-count" in w for w in out.get("warnings", [])))


if __name__ == "__main__":
    unittest.main()
