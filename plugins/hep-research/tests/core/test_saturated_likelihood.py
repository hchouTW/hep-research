"""The built-in binned Poisson likelihood summed relative to its saturated value (ModelSpec.objective): its rounding does not grow with the
counts, so fits at 1e7 events and more are right. sci-fix INTERVALS-PROFILE-STEP-TOO-COARSE (follow-up). The expected numbers are
closed forms."""
import math
import random
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))

from core.stats import intervals as iv  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402

OBSERVED, BACKGROUND, WIDTH = (31, 24), 9.0, 0.12


def card(unit, start=0.0, observed=OBSERVED):
    """Two bins: signal unit * mu, background BACKGROUND with a common uncertainty WIDTH."""
    return {"channels": [{"name": "SR", "role": "signal-region", "observed": list(observed)}],
            "samples": [{"name": "signal", "channel": "SR", "yields": [unit] * 2, "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "background", "channel": "SR", "yields": [BACKGROUND] * 2,
                         "modifiers": [{"type": "constrained-normalization", "parameter": "b"}]}],
            "parameters": [{"name": "mu", "role": "poi", "init": start, "lower": 0.0}, {"name": "b", "role": "nuisance", "init": 0.0}],
            "constraints": [{"parameter": "b", "kind": "auxiliary-measurement", "aux_id": "b", "form": "gaussian", "width": WIDTH}]}


class LargeCounts(unittest.TestCase):
    CASES = ((556046903, 247828165, 361828453, 0.235, 0.167), (53293719, 37618753, 22178759, 0.277, 0.031),
             (4127703311, 1500000000, 2600000000, 0.08, 0.21))

    def model(self, n, signal, background, ws, wb):
        doc = card(1.0, 1.0, (n,))
        doc["samples"][0]["yields"], doc["samples"][1]["yields"] = [signal], [background]
        doc["samples"][0]["modifiers"].append({"type": "constrained-normalization", "parameter": "a"})
        doc["parameters"].append({"name": "a", "role": "nuisance", "init": 0.0})
        doc["constraints"][0]["width"] = wb
        doc["constraints"].append({"parameter": "a", "kind": "auxiliary-measurement", "aux_id": "a", "form": "gaussian", "width": ws})
        return ms.from_document(doc)

    def test_one_bin_closed_form(self):
        """One bin: the best fit is (n - B) / S and sigma^2 = (mu w_S)^2 + (B w_B / S)^2 + n / S^2, up to the interpolation's slope."""
        for case in self.CASES:
            with self.subTest(case[0]):
                n, signal, background, ws, wb = case
                prob = iv.Problem(self.model(*case))
                best = prob.fit(None, None)
                self.assertTrue(best.ok, best.reasons)
                exact = (n - background) / signal
                sigma = math.sqrt(sum((v * ms.code4_poly(1 + w, 1 - w)[0]) ** 2 for v, w in ((exact, ws), (background / signal, wb))) + n / signal ** 2)
                self.assertAlmostEqual(best.x[0], exact, delta=1e-3 * sigma)
                w = iv.wald_interval(prob, best, 0.6827, "unified")
                self.assertTrue(w["hessian_pd"])
                self.assertAlmostEqual(w["sigma"] / sigma, 1.0, delta=1e-2)

    def test_saturated_sum_is_the_likelihood_up_to_a_constant(self):
        rng = random.Random(5)
        for form in ("gaussian", "lognormal", "poisson"):
            doc = card(3.0, 1.0, (0, 17))
            doc["constraints"][0]["form"] = form
            if form == "poisson":
                doc["parameters"][1].update(init=1.0, lower=0.0)
            model = ms.from_document(doc)
            for _ in range(20):
                th = [rng.uniform(0.1, 9.0), rng.uniform(0.2, 2.0)]
                self.assertAlmostEqual(model.objective(th) + model.objective_constant(), model.nll(th), delta=1e-10 * max(1.0, abs(model.nll(th))))
            other = {"observed": [4, 9], "aux": [1.3]}
            self.assertAlmostEqual(model.objective(th, other) + model.objective_constant(other), model.nll(th, other), places=9)
            self.assertEqual(model.objective([-1.0, 1.0]), math.inf)

    def test_the_printed_value_is_the_absolute_one(self):
        model = ms.from_document(card(1.0, 1.0))
        best = iv.Problem(model).fit(None, None)
        self.assertAlmostEqual(best.as_dict(model.names)["nll"], model.nll(best.x), places=9)


if __name__ == "__main__":
    unittest.main()
