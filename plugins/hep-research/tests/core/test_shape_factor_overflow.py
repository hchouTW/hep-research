"""FIX-SHAPE-FACTOR-OVERFLOW (sci-fix SHAPE-FACTOR-OVERFLOW): a normalization factor of the shape model that overflows a
float (log-normal exp(sigma t), or code1 hi**t, at a huge nuisance value proposed by a fit step) makes the NLL INVALID,
so the fit backs off or is judged failed, instead of raising OverflowError out of newton_fit and main (exit 1 with a
traceback). Regression input: card F, item j = 1191 of the T2-F3 study shape_significance_toy_size2 (campaign
shape-toy-size2, chunk c0024), whose inner toy 97 overflowed at FORK. Covers shape-significance, shape-limit,
shape-gof and contour (_ShapeModel and _TwoPoiModel share _factor). At the parent commit 36878f9cf every test fails
(OverflowError) except test_finite_factors_unchanged (bit identity) and test_shape_gof_and_limit_on_the_crash_card (the
gof and limit CLI on the observed crash card, which did not overflow before the fix either)."""
import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from core.stats import likelihood_limits as ll  # noqa: E402

# card F of T2-F3 shape_significance_toy_size2, recentered at item j = 1191 (the study's own run seed below)
CRASH_CARD = {
    "bins": [{"n": 8, "b": 7.725995362704784, "s": 0.5489648717859582},
             {"n": 6, "b": 5.599915545503762, "s": 1.1077400198273304},
             {"n": 4, "b": 4.0540009267342025, "s": 1.7427716944644527},
             {"n": 1, "b": 2.605376796227055, "s": 1.705756272890358},
             {"n": 0, "b": 1.6720575386430947, "s": 1.0478681702003714}],
    "nuisances": [
        {"name": "bn", "kind": "background_norm", "sigma": 0.1110014546450803},
        {"name": "sn", "kind": "signal_norm", "constraint": "lognormal", "sigma": 0.1},
        {"name": "bt", "kind": "background_shape",
         "up": [7.149426342013697, 5.383702162744605, 4.0540009267342025, 2.713483487606634, 1.8161997938158665],
         "down": [8.30256438339587, 5.81612892826292, 4.0540009267342025, 2.4972701048474764, 1.527915283470323]},
        {"name": "st", "kind": "signal_shape",
         "up": [0.5925341641475695, 1.1567554737341432, 1.7427716944644527, 1.6077253650767325, 0.9062679700251345],
         "down": [0.5053955794243469, 1.0587245659205176, 1.7427716944644527, 1.8037871807039834,
                  1.1894683703756082]}]}
CRASH_SEED = 2243930772727726817
# inner toy 97 of that run (shape_toy_generator, conditional-fluctuated-aux at mu = 0, rng seed * 1000003 + 97)
TOY_NS = [2, 7, 0, 0, 0]
TOY_AUX = [-0.7915671883938712, -0.459783036923862, -2.6584285440433026, -1.140757531722214]


def contour_card():
    """Two-POI variant of the crash card (no signal shape; s1 = s), observed counts [0, 7, 0, 0, 0]: its global fit
    overflowed in contour at FORK."""
    s2 = [1.0, 1.0, 1.0, 1.705756272890358, 0.2]
    return {"bins": [{"n": n, "b": x["b"], "s1": x["s"], "s2": v}
                     for n, x, v in zip([0, 7, 0, 0, 0], CRASH_CARD["bins"], s2)],
            "nuisances": [d for d in CRASH_CARD["nuisances"] if d["kind"] != "signal_shape"]}


def shape_model(doc):
    bins, nuis, chol = ll._load_shape(doc)
    return ll._ShapeModel(bins, nuis, chol)


def run_cli(args, doc):
    with tempfile.TemporaryDirectory() as scratch_dir:
        path = Path(scratch_dir) / "card.json"
        path.write_text(json.dumps(doc))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = ll.main([args[0], "--input", str(path), *args[1:]])
    return code, json.loads(out.getvalue())


class Oracle(unittest.TestCase):
    """The factor and the NLL at an overflowing nuisance value."""

    def test_overflowing_lognormal_factor_is_inf_and_nll_invalid(self):
        model = shape_model(CRASH_CARD)
        sn = model.nuis[1]
        self.assertEqual(model._factor(sn, 1e4), math.inf)          # exp(0.1 * 1e4) is above the float range
        th = [0.0, 1e4, 0.0, 0.0]
        self.assertEqual(model.nll(1.0, th, TOY_NS, TOY_AUX), ll.INVALID)

    def test_overflowing_code1_factor_is_invalid(self):
        doc = {"bins": [{"n": 3, "b": 2.0, "s": 1.0}, {"n": 1, "b": 1.0, "s": 2.0}],
               "nuisances": [{"name": "k", "kind": "background_norm", "hi": 1.5, "lo": 0.7, "interpolation": "code1"}]}
        model = shape_model(doc)
        self.assertEqual(model._factor(model.nuis[0], 5000.0), math.inf)    # 1.5 ** 5000 overflows
        self.assertEqual(model.nll(1.0, [5000.0], [3, 1], model.aux_obs()), ll.INVALID)
        self.assertEqual(model.nll(1.0, [-5000.0], [3, 1], model.aux_obs()), ll.INVALID)  # 0.7 ** -5000

    def test_two_poi_nll_invalid_at_overflow(self):
        bins1, bins2, nuis, chol = ll._load_two_poi(contour_card())
        model = ll._TwoPoiModel(bins1, bins2, nuis, chol)
        self.assertEqual(model.nll(1.0, 1.0, [0.0, 1e4, 0.0], [0, 7, 0, 0, 0], [0.0] * 3), ll.INVALID)

    def test_finite_factors_unchanged(self):
        """Bit-identity: below the float range the factor is the same expression as before the fix."""
        model = shape_model(CRASH_CARD)
        sn, bn = model.nuis[1], model.nuis[0]
        for t in (-7000.0, -3.0, -0.5, 0.0, 0.25, 1.0, 4.0, 7000.0):
            self.assertEqual(model._factor(sn, t), math.exp(0.1 * t))
            self.assertEqual(model._factor(bn, t), 1.0 + bn["sigma"] * t)


class CrashToyFits(unittest.TestCase):
    """Toy 97 of the crash run through the fit path of each single-POI operation: no exception, finite results."""

    def setUp(self):
        self.model = shape_model(CRASH_CARD)

    def test_shape_significance_q0(self):
        q0, g = ll._q0_shape(self.model, TOY_NS, TOY_AUX)
        self.assertTrue(math.isfinite(q0) and math.isfinite(g[2]))

    def test_shape_gof_statistic(self):
        t, mu, th = ll._gof_stat(self.model, TOY_NS, TOY_AUX, None)
        self.assertTrue(math.isfinite(t) and mu >= 0.0 and all(math.isfinite(x) for x in th))

    def test_shape_limit_q(self):
        for mu in (0.5, 1.0, 2.0):
            self.assertTrue(math.isfinite(self.model.q(mu, TOY_NS, TOY_AUX)))


class DeclaredFailureStates(unittest.TestCase):
    """Through main: a JSON result with a status the contract declares, never an exception."""

    def test_shape_significance_crash_run(self):
        code, out = run_cli(["shape-significance", "--seed", str(CRASH_SEED), "--toys", "100"], CRASH_CARD)
        self.assertIn((code, out["status"]), {(0, "ok"), (3, "incomplete")})
        self.assertEqual(out["toys"], 100)

    def test_shape_gof_and_limit_on_the_crash_card(self):
        code, out = run_cli(["shape-gof", "--seed", "202664001", "--toys", "100"], CRASH_CARD)
        self.assertIn((code, out["status"]), {(0, "ok"), (3, "incomplete")})
        code, out = run_cli(["shape-limit", "--seed", "202664001"], CRASH_CARD)
        self.assertIn((code, out["status"]), {(0, "ok"), (1, "failed"), (3, "incomplete")})

    def test_contour_card(self):
        code, out = run_cli(["contour"], contour_card())
        self.assertIn((code, out["status"]), {(0, "ok"), (1, "failed"), (3, "incomplete")})
        self.assertIn("fit_diagnostics", out)


if __name__ == "__main__":
    unittest.main()
