"""propagation_fit.py break-toys, cr-flux-fits N2-2: the break-presence test calibrated by linear-Gaussian toys.

Rule: VALIDATION.md CRFLUX-N2 (N2-2 toy rule). Fixed break templates (finite slope, one provider point each) are
projected off the null fit's linear design; each template has its own amplitude >= 0; T is the maximum of the
projected q over the templates (Davies: the break position is not identified under the null); toys e ~ N(0, I); p =
(1 + #{T_i >= T_obs}) / (n + 1). Offline: no provider runs (a fake model with USINE's injection-break form).
Checks: the toy distribution of one template (1/2 delta_0 + 1/2 chi2_1); a roughly uniform p under the null; an
injected break is recovered at its position; a template in the span is refused; the one-sided amplitude; the seed;
record mode stops at break-templates, then break-jacobian; the configuration's refusals.
"""
import math
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

try:
    import numpy as np
    from scipy import stats
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

S_SMOOTH = 0.1                                            # USINE BPLINJ smoothness s of the N2 configuration
LN_RIGIDITY = [math.log(10.0) + i * (math.log(3000.0) - math.log(10.0)) / 39 for i in range(40)]   # 40 bins, 10 GV-3 TV
SIGMA = 0.01


def break_term(s, rb):
    """ln of (1 + (R/R_b)^(s/S))^S, the injection break factor (usine_translate.py BPLINJ)."""
    return np.array([S_SMOOTH * np.logaddexp(0.0, s * (x - math.log(rb)) / S_SMOOTH) for x in LN_RIGIDITY])


def null_design():
    """Whitened columns of a + g ln R (the normalisation and the slope)."""
    return np.column_stack([np.ones(len(LN_RIGIDITY)), np.array(LN_RIGIDITY)]) / SIGMA


def templates(slopes=(-0.2, 0.2), positions=(50, 113, 256, 577, 1305)):
    out, keys = [], []
    for rb in positions:
        for s in slopes:
            out.append((break_term(s, rb) - break_term(0.0, rb)) / SIGMA)
            keys.append((rb, s))
    return out, keys


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class BreakToysCore(unittest.TestCase):

    def test_one_template_follows_half_chi2(self):
        import propagation_fit as pf
        X = null_design()
        c, _ = templates(slopes=(0.2,), positions=(256,))
        rec, T = pf.break_toys_core(X, c, np.zeros(len(LN_RIGIDITY)), 20000, 3)
        self.assertAlmostEqual(rec["toys"]["fraction_zero"], 0.5, delta=0.015)
        self.assertAlmostEqual(float(np.mean(T > stats.chi2.isf(0.10, 1))), 0.05, delta=0.006)
        self.assertEqual(rec["p_value"], 1.0)            # T_obs = 0: every toy is >= 0

    def test_null_p_values_are_roughly_uniform(self):
        import propagation_fit as pf
        X = null_design()
        c, _ = templates()
        units, _, _ = pf.break_projection(X, c)
        _, T = pf.break_toys_core(X, c, np.zeros(len(LN_RIGIDITY)), 5000, 11)
        rng = np.random.default_rng(99)
        p = []
        for _ in range(400):   # data drawn under the null: a + g ln R plus noise, refitted linearly
            e = rng.standard_normal(len(LN_RIGIDITY)) + X @ rng.normal(size=2)
            t_obs = pf.break_statistic(units, e[None, :])[0][0]
            p.append(pf.break_p_value(T, t_obs))
        p = np.array(p)
        # T has an atom at 0 (every z_k <= 0), so p = 1 there; below it P(p <= alpha) = alpha (400 draws: sd <= 0.025)
        for alpha in (0.05, 0.1, 0.25, 0.5):
            self.assertAlmostEqual(float(np.mean(p <= alpha)), alpha, delta=0.06, msg=alpha)

    def test_injected_break_is_recovered(self):
        import propagation_fit as pf
        X = null_design()
        c, keys = templates()
        rng = np.random.default_rng(5)
        e = rng.standard_normal(len(LN_RIGIDITY)) + (break_term(0.35, 577) - break_term(0.0, 577)) / SIGMA + X @ [3.0, -0.2]
        rec, _ = pf.break_toys_core(X, c, e, 10000, 7)
        # the break position is recovered; the slope sign is not identifiable here: after the projection off the null
        # design the -0.2 and +0.2 templates at one position are the same unit vector (u.u = 1), so the argmax between
        # them is a rounding tie (+0.2 on Linux x86_64, -0.2 on the hostile-paths runner)
        self.assertEqual(keys[rec["argmax"]][0], 577)
        self.assertLess(rec["p_value"], 1e-3)
        self.assertGreater(rec["T_obs"], 25.0)

    def test_first_order_column_and_span_are_refused_or_tiny(self):
        """The delta_gamma -> 0 column is (1/2) ln(R/R_b): in the span of the normalisation and the slope."""
        import propagation_fit as pf
        X = null_design()
        first_order = 0.5 * (np.array(LN_RIGIDITY) - math.log(256.0)) / SIGMA
        with self.assertRaises(pf.FitRefused) as cm:
            pf.break_projection(X, [first_order])
        self.assertEqual(cm.exception.reason, "break-template-degenerate")
        small = (break_term(1e-4, 256) - break_term(0.0, 256)) / SIGMA
        finite = (break_term(0.2, 256) - break_term(0.0, 256)) / SIGMA
        _, proj, raw = pf.break_projection(X, [small, finite])
        self.assertLess(proj[0] / raw[0], 1e-3)
        self.assertGreater(proj[1] / raw[1], 0.1)

    def test_one_sided_amplitude_and_seed(self):
        import propagation_fit as pf
        X = null_design()
        c, _ = templates(slopes=(0.2,), positions=(256,))
        units, _, _ = pf.break_projection(X, c)
        T, Q, Z = pf.break_statistic(units, -5.0 * units.T)
        self.assertEqual(float(T[0]), 0.0)
        self.assertAlmostEqual(float(Z[0, 0]), -5.0)
        a = pf.break_toys_core(X, c, np.zeros(len(LN_RIGIDITY)), 1000, 42)[1]
        b = pf.break_toys_core(X, c, np.zeros(len(LN_RIGIDITY)), 1000, 42)[1]
        self.assertEqual(a.tolist(), b.tolist())
        self.assertEqual(pf.break_p_value(np.array([0.0, 1.0, 2.0, 3.0]), 2.0), 3 / 5)


class _DS:
    def __init__(self):
        self.name, self.chol, self.y = "p", SIGMA * np.eye(len(LN_RIGIDITY)), None


class _Ev:
    def __init__(self, record):
        self.cache, self.missing, self.record = {}, {}, record

    def components(self, values):
        key = tuple(sorted((k, repr(float(v))) for k, v in values.items()))
        if key not in self.cache:
            if self.record:
                self.missing[key] = dict(values)
                return {"p": np.full((1, len(LN_RIGIDITY)), np.nan)}
            self.cache[key] = self.predict(values)
        return {"p": self.cache[key]}

    @staticmethod
    def predict(v):
        x = np.array(LN_RIGIDITY)
        return (v["a"] + v["g"] * x + break_term(v["dg"], v["rb"]))[None, :]

    def barrier(self, stage):
        import propagation_fit as pf
        if self.missing:
            reqs = list(self.missing.values())
            for key, vals in self.missing.items():
                self.cache[key] = self.predict(vals)     # the "campaign" evaluates them
            self.missing = {}
            raise pf.CacheIncomplete(stage, reqs)


class _Model:
    """The parts of propagation_fit.Model that break_toys uses: two free null parameters (a, g), the break
    parameters dg and rb fixed; one dataset, one pseudo-component, no multipliers."""

    def __init__(self, y, record=False):
        self.domain = {"a": {"min": -10, "max": 10}, "g": {"min": -3, "max": 3}, "dg": {"min": -1, "max": 1},
                       "rb": {"min": 50, "max": 2000}}
        self.datasets, self.ev, self.y = [_DS()], _Ev(record), np.asarray(y)
        self.channels, self.mult_of_channel, self.n_nu, self.nuisances = ["total"], {}, 0, []

    def coords(self, free):
        names = [n for n in ("a", "g") if n in free]
        return names, ["linear"] * len(names), [(self.domain[n]["min"], self.domain[n]["max"]) for n in names]

    def values(self, names, scales, t, fixed):
        out = dict(fixed)
        out.update({n: float(x) for n, x in zip(names, t)})
        return out

    def has_priors(self):
        return False

    def n_points(self):
        return len(LN_RIGIDITY)

    def pieces(self, comps, ys=None, aux=None, extra_cov=None):
        return np.linalg.solve(self.datasets[0].chol, self.y - comps["p"].sum(axis=0)), np.zeros((len(LN_RIGIDITY), 0))

    def profiled(self, comps, ys=None, aux=None, extra_cov=None):
        return self.pieces(comps)[0], np.zeros(0)


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class BreakToysRecordMode(unittest.TestCase):
    FAMILY = {"name": "null", "free": ["a", "g"], "fixed": {}}
    FIXED = {"dg": 0.0, "rb": 2000.0}

    def doc(self, **kw):
        d = {"fit": "null.json", "family": "null", "point_coordinates": {"a": 1.0, "g": -0.5},
             "jacobian_steps": {"a": 1e-3, "g": 1e-3},
             "break": {"slope": "dg", "position": "rb", "slopes": [-0.2, 0.2], "positions_gv": [50, 256, 1305]},
             "toys": {"n": 2000, "seed": 7}, "observed_fit_delta": {"value": 30.0, "jitter": 0.15}}
        d.update(kw)
        return d

    def measured(self, dg=0.0, rb=2000.0, seed=1):
        rng = np.random.default_rng(seed)
        truth = _Ev.predict({"a": 1.0, "g": -0.5, "dg": dg, "rb": rb})[0]
        return truth + SIGMA * rng.standard_normal(len(LN_RIGIDITY))

    def test_barriers_then_an_injected_break_is_recovered(self):
        import propagation_fit as pf
        model = _Model(self.measured(dg=0.3, rb=256.0), record=True)
        stages = []
        for _ in range(4):
            try:
                out = pf.break_toys(model, self.FAMILY, self.FIXED, self.doc())
                break
            except pf.CacheIncomplete as stop:
                stages.append((stop.stage, len(stop.requests)))
        self.assertEqual(stages, [("break-templates", 1 + 6), ("break-jacobian", 4)])
        # position only: the +s and -s templates differ by s (ln R - ln R_b), which is in the null span, so the slope
        # sign of the maximum is a rounding tie (see test_injected_break_is_recovered)
        self.assertEqual(out["T_obs_template"]["position_gv"], 256.0)
        self.assertIn(out["T_obs_template"]["slope"], (-0.2, 0.2))
        self.assertLess(out["p_value"], 1e-2)
        self.assertEqual(out["toys"]["n"], 2000)
        self.assertEqual(len(out["templates"]), 6)
        self.assertIn("NOT the test", out["wilks_local_reference"]["note"])
        self.assertEqual(out["observed_fit_delta"]["role"], "cross-check of the primary linear-model T_obs")

    def test_null_data_give_no_detection(self):
        import propagation_fit as pf
        out = pf.break_toys(_Model(self.measured(seed=4)), self.FAMILY, self.FIXED, self.doc())
        self.assertGreater(out["p_value"], 0.01)

    def test_refusals(self):
        import propagation_fit as pf
        m = _Model(self.measured())
        bad = [self.doc(toys={"n": 999}),
               self.doc(point_coordinates={"a": 1.0}),
               self.doc(**{"break": {"slope": "a", "position": "rb", "slopes": [0.2], "positions_gv": [256]}}),
               self.doc(**{"break": {"slope": "dg", "position": "rb", "slopes": [0.0], "positions_gv": [256]}}),
               self.doc(**{"break": {"slope": "dg", "position": "rb", "slopes": [0.2], "positions_gv": [20]}}),
               self.doc(jacobian_steps={"a": 0.0, "g": 1e-3})]
        for d in bad:
            with self.assertRaises(pf.FitInputError):
                pf.break_toys(m, self.FAMILY, self.FIXED, d)
        with self.assertRaises(pf.FitInputError):    # the null must fix the slope at 0
            pf.break_toys(m, self.FAMILY, {"dg": 0.1, "rb": 2000.0}, self.doc())


if __name__ == "__main__":
    unittest.main()
