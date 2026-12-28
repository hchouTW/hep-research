"""Auxiliary values of a model-spec document (core/stats/model_spec.py from_document): one per constrained parameter.

Implementations read them in different orders (the builtin by first use in the samples, likelihood-limits-shape the
background's nuisance and then the signal's), and a list has no names: a list in another order was exchanged with no
error. Values are given by name; a list whose order is ambiguous is refused.
Oracle: SciPy Poisson and normal log densities at expected counts written out here (nuisances at +-1, where the factor
is hi or lo by definition). Tolerance 1e-6. All inputs SYNTHETIC."""
import itertools
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import model_adapters  # noqa: E402,F401
from core.stats import model_spec as ms  # noqa: E402

try:
    from scipy import stats
except ImportError:  # the optional numerical stack
    stats = None

BUILTIN, SHAPE = ("builtin", "binned-poisson"), ("adapter", "likelihood-limits-shape")
AUX = {"alpha": 0.5, "beta": -2.0}
POINT = {"mu": 1.2, "alpha": 1.0, "beta": -1.0}


def card(implementation, signal_first=True, constraints=("alpha", "beta")):
    kind, ref = implementation
    samples = [{"name": n, "channel": "c", "yields": y, "modifiers": m + [
        {"type": "constrained-normalization", "parameter": p, "hi": hi, "lo": lo}]}
        for n, y, m, p, hi, lo in (("s", [5.0, 8.0], [{"type": "poi", "parameter": "mu"}], "alpha", 1.1, 0.9),
                                   ("b", [20.0, 10.0], [], "beta", 1.2, 0.8))]
    return {"poi": "mu", "ensemble": "plug-in", "samples": samples if signal_first else samples[::-1],
            "channels": [{"name": "c", "role": "signal-region", "observed": [27, 15]}],
            "constraints": [{"parameter": p, "kind": "auxiliary-measurement", "aux_id": p + "-aux", "form": "gaussian"}
                            for p in constraints],
            "nll": {"family": "binned-poisson", "constants": "theta-free-dropped", "implementation": {"kind": kind, "ref": ref}}}


CARDS = [(i, first, order) for i in (BUILTIN, SHAPE) for first in (True, False)
         for order in itertools.permutations(("alpha", "beta"))]


def expected(aux):
    nu = [1.2 * 1.1 * s + 0.8 * b for s, b in ((5.0, 20.0), (8.0, 10.0))]
    full = -sum(stats.poisson.logpmf(n, v) for n, v in zip((27, 15), nu)) - sum(
        stats.norm.logpdf(POINT[p] - a) for p, a in aux.items())
    return float(full - sum(math.lgamma(n + 1) for n in (27, 15)) - math.log(2 * math.pi))


@unittest.skipUnless(stats, "SciPy is an optional dependency")
class Values(unittest.TestCase):
    def test_a_list_is_never_read_in_another_order(self):
        accepted = 0
        for implementation, first, order in CARDS:
            with self.subTest(implementation=implementation, signal_first=first, constraints=order):
                try:
                    m = ms.from_document(card(implementation, first, order), dataset={"aux": [AUX[p] for p in order]})
                except ms.ModelSpecError as exc:
                    self.assertIn("by name", str(exc))
                    continue
                accepted += 1
                self.assertAlmostEqual(m.nll(POINT), expected(AUX), delta=1e-6)
        self.assertEqual(accepted, 4)     # a list in the order of the implementation keeps working

    def test_a_list_of_expected_values_gives_the_generated_point(self):
        """Oracle (analytic, general result): when the counts and the auxiliary values equal their expectations at one
        parameter point, the maximum-likelihood estimates are that point (Cowan, Cranmer, Gross and Vitells,
        arXiv:1007.1727v3, sec. 3.2, eqs. (23)-(25), p. 10). With 100 times the yields the counts at POINT are the
        integers 2260 and 1856, and the auxiliary values, listed in the order of the constraints, are alpha = 1 and
        beta = -1: an accepted list must put the minimum of -ln L at POINT (steps of 0.01 in every parameter go up).
        Negative control: with the two auxiliary values exchanged, as an accepted list was read before the fix, the
        minimum is elsewhere."""
        steps = [(p, d) for p in POINT for d in (0.01, -0.01)]

        def at_minimum(m):
            here = m.nll(POINT)
            return all(m.nll({**POINT, p: POINT[p] + d}) > here for p, d in steps)
        accepted = 0
        for implementation, first, order in CARDS:
            doc = card(implementation, first, order)
            for sample in doc["samples"]:
                sample["yields"] = [100.0 * y for y in sample["yields"]]
            doc["channels"][0]["observed"] = [2260, 1856]
            with self.subTest(implementation=implementation, signal_first=first, constraints=order):
                try:
                    m = ms.from_document(doc, dataset={"aux": [POINT[p] for p in order]})
                except ms.ModelSpecError as exc:
                    self.assertIn("by name", str(exc))
                    continue
                accepted += 1
                self.assertTrue(at_minimum(m), m.aux_obs())
                self.assertFalse(at_minimum(ms.from_document(doc, dataset={"aux": [POINT[p] for p in reversed(order)]})))
        self.assertEqual(accepted, 4)

    def test_values_by_name(self):
        for implementation, first, order in CARDS:
            with self.subTest(implementation=implementation, signal_first=first, constraints=order):
                doc = card(implementation, first, order)
                m = ms.from_document(doc, dataset={"aux": AUX})
                self.assertAlmostEqual(m.nll(POINT), expected(AUX), delta=1e-6)
                self.assertEqual(dict(zip(m.aux_names, m.aux_obs())), AUX)
                other = {"alpha": -1.0, "beta": 0.25}
                self.assertAlmostEqual(m.nll(POINT, {"aux": other}), expected(other), delta=1e-6)
                doc["nll"]["data_sha256"] = m.data_sha256()       # the hash covers the bound values, not their spelling
                ms.from_document(doc, dataset={"aux": dict(reversed(AUX.items()))})
                doc["nll"]["data_sha256"] = "0" * 64
                with self.assertRaises(ms.ModelSpecError):
                    ms.from_document(doc, dataset={"aux": AUX})


class Reading(unittest.TestCase):
    def test_toys_take_values_by_name(self):
        for implementation, first, order in CARDS:
            m = ms.from_document(card(implementation, first, order))
            toy = m.toy_generator("conditional-fixed-aux", POINT, AUX)(random.Random(1), 0)
            self.assertEqual(dict(zip(m.aux_names, toy.aux)), AUX)

    def test_equal_values_need_no_order(self):
        for implementation, first, order in CARDS:
            m = ms.from_document(card(implementation, first, order), dataset={"aux": [0.3, 0.3]})
            self.assertEqual(m.aux_obs(), [0.3, 0.3])

    def test_refusals(self):
        for implementation in (BUILTIN, SHAPE):
            for aux, text in (({"alpha": 0.5}, "missing ['beta']"), ({**AUX, "gamma": 1.0}, "unknown ['gamma']"),
                              ({"alpha": 0.5, "beta": [1.0]}, "aux.beta"), ({"alpha": 0.5, "beta": math.nan}, "aux.beta"),
                              ([0.5], ""), ([0.5, 0.5, 0.5], "")):
                with self.subTest(implementation=implementation, aux=aux):
                    with self.assertRaises(ms.ModelSpecError) as caught:
                        ms.from_document(card(implementation), dataset={"aux": aux})
                    self.assertIn(text, str(caught.exception))
        chi2 = {"schema": "model-spec/1", "parameters": [{"name": "c", "role": "poi", "init": 1.0}],
                "nll": {"family": "gaussian-chi2", "implementation": {"kind": "builtin", "ref": "gaussian-chi2/constant"}}}
        with self.assertRaisesRegex(ms.ModelSpecError, "does not name its auxiliary values"):
            ms.from_document(chi2, dataset={"x": [0.0], "y": [1.0], "cov": [[1.0]], "aux": {"c": 1.0}})

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            model, dataset = Path(folder, "model.json"), Path(folder, "dataset.json")
            model.write_text(json.dumps(card(BUILTIN, True, ("beta", "alpha"))))
            for aux, code in ((AUX, 0), ([-2.0, 0.5], 2)):
                dataset.write_text(json.dumps({"aux": aux}))
                run = subprocess.run([sys.executable, str(ROOT / "core/stats/model_spec.py"), "check", "--model", str(model),
                                      "--dataset", str(dataset)], capture_output=True, text=True, timeout=120)
                self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        self.assertIn('{\\"aux\\": {\\"alpha\\": ..., \\"beta\\": ...}}', run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
