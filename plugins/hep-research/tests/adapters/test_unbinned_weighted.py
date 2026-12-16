"""hep-statistics MOD-1: event weights in adapters/unbinned-fit/assets/unbinned_fit.py (weighted-fit). SYNTHETIC, seeded.

Four-part set (spec Part B 7.1):
- oracle: the general sWeights covariance (stacked yield, W and parameter equations) reproduces the independent
  single-parameter implementation of skills/hep-statistics/scripts/sweighted_fit.py (chain(), asymptotic) to 1e-6
  relative; unit weights give the unweighted fit's parameters and Hesse errors;
- coverage (fast tier, thresholds fixed before the first run from the population value E_gen[1/eff] = 2.0 for the
  signal): efficiency weights w = 1/eff, 200 toys: pull width of n_sig with the sandwich covariance in [0.85, 1.15],
  mean pull within 0.25, and the naive inverse weighted Hessian too small (pull width above 1.2); sWeights, 150 toys:
  pull width of n_sig with the asymptotic covariance in [0.85, 1.15];
- negative benchmarks: an undeclared weight kind is rejected; malformed weights and discriminants are rejected;
- label and ledger: the applicability items (weights-declared, sweights-factorization, effective-events,
  fit-converged) and the model-spec weight block.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:  # pragma: no cover
    np = None


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TRUTH = {"n_sig": 400.0, "n_bkg": 1600.0, "mu": 5.0, "sigma": 0.4, "slope": -0.2}
CFG = {"range": [0.0, 10.0], "truth": TRUTH, "weights": {"kind": "known"}}


def efficiency(x):
    return 0.2 + 0.06 * x


def efficiency_sample(fitter, rng):
    x = fitter.generate(TRUTH, 0.0, 10.0, rng)
    keep = rng.random(x.size) < efficiency(x)
    return x[keep], 1.0 / efficiency(x[keep])


def sweight_sample(fitter, rng):
    """m on [0, 1]: signal Gaussian (0.5, 0.05), background flat; x on [0, 10]: signal 70% Gaussian (5, 0.4) and 30%
    exponential (slope -0.2), background flat, independent of m within each component."""
    ns, nb = rng.poisson(1000), rng.poisson(2000)
    ms = rng.normal(0.5, 0.05, 3 * ns)
    ms = ms[(ms >= 0) & (ms <= 1)][:ns]
    xs = fitter.generate({"n_sig": 700.0, "n_bkg": 300.0, "mu": 5.0, "sigma": 0.4, "slope": -0.2}, 0.0, 10.0, rng)
    xs = rng.permutation(xs)[:ms.size] if xs.size >= ms.size else np.concatenate(
        [xs, fitter.generate({"n_sig": 700.0, "n_bkg": 300.0, "mu": 5.0, "sigma": 0.4, "slope": -0.2}, 0.0, 10.0, rng)])[:ms.size]
    m = np.concatenate([ms, rng.uniform(0, 1, nb)])
    x = np.concatenate([xs, rng.uniform(0, 10, nb)])
    norm = 0.5 * (math.erf(0.5 / (0.05 * math.sqrt(2))) * 2)
    fs = np.exp(-0.5 * ((m - 0.5) / 0.05) ** 2) / (0.05 * math.sqrt(2 * math.pi) * norm)
    return x, np.column_stack([fs, np.ones_like(m)]), ms.size


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Oracles(unittest.TestCase):
    def setUp(self):
        self.fitter = load("adapters/unbinned-fit/assets/unbinned_fit.py", "mod1_unbinned_fit")

    def test_sweights_covariance_equals_sweighted_fit(self):
        swf = load("skills/hep-statistics/scripts/sweighted_fit.py", "mod1_sweighted_fit")
        rng = np.random.default_rng(7)
        ms = rng.normal(0.5, 0.05, 3000)
        ms = ms[(ms >= 0) & (ms <= 1)][:1000]
        m = np.concatenate([ms, rng.uniform(0, 1, 2000)])
        t = np.concatenate([rng.exponential(1.0, ms.size), rng.exponential(3.0, 2000)])
        ref = swf.chain(m, t, 0.5, 0.05)
        F = np.column_stack([swf.f_sig(m, 0.5, 0.05), np.ones_like(m)])
        _, _, allw = self.fitter.sweights(F)
        w = allw[:, 0]
        tau = float(np.sum(w * t) / np.sum(w))
        g = t / tau ** 2 - 1 / tau
        V = self.fitter.sweights_covariance(F, 0, [tau], g[:, None], [[w.sum() / tau ** 2]], [0.0])
        self.assertLess(abs(tau / ref["tau"] - 1), 1e-12)
        self.assertLess(abs(math.sqrt(V[0, 0]) / ref["sigma"]["asymptotic"] - 1), 1e-6)

    def test_unit_weights_equal_the_unweighted_fit(self):
        rng = np.random.default_rng(3)
        x = self.fitter.generate(TRUTH, 0.0, 10.0, rng)
        a = self.fitter.fit(x, 0.0, 10.0, TRUTH)
        b = self.fitter.weighted_fit(x, np.ones_like(x), 0.0, 10.0, TRUTH)
        for k in self.fitter.NAMES:
            self.assertLess(abs(a["parameters"][k] - b["parameters"][k]), 1e-4 * a["hesse_errors"][k])
            self.assertLess(abs(b["errors_naive"][k] / a["hesse_errors"][k] - 1), 1e-3)
            self.assertLess(abs(b["errors"][k] / a["hesse_errors"][k] - 1), 0.15)   # information equality, N ~ 2000

    def test_model_spec_weight_block(self):
        from core.stats import model_spec as ms
        rng = np.random.default_rng(4)
        x, w = efficiency_sample(self.fitter, rng)
        th = [TRUTH[k] for k in self.fitter.NAMES]
        doc = {"schema": "model-spec/1",
               "nll": {"family": "unbinned-extended", "implementation": {"kind": "adapter", "ref": "unbinned-gauss-exp"},
                       "constants": "theta-free-dropped", "dropped_terms": ["ln N!"], "normalization": {"method": "analytic"}},
               "properties": {"extended": True, "weighted_events": True}}
        model = ms.from_document(doc, dataset={"x": x.tolist(), "w": w.tolist(), "range": [0.0, 10.0]})
        self.assertEqual(model.nll(th), self.fitter.weighted_nll(th, x, w, 0.0, 10.0))
        plain = ms.from_document({**doc, "properties": {"extended": True, "weighted_events": False}},
                                 dataset={"x": x.tolist(), "range": [0.0, 10.0]})
        self.assertEqual(plain.nll(th), self.fitter.nll(th, x, 0.0, 10.0))
        self.assertEqual(self.fitter.weighted_nll(th, x, np.ones_like(x), 0.0, 10.0), self.fitter.nll(th, x, 0.0, 10.0))


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Coverage(unittest.TestCase):
    def setUp(self):
        self.fitter = load("adapters/unbinned-fit/assets/unbinned_fit.py", "mod1_unbinned_fit_cov")

    def test_efficiency_weights_sandwich(self):
        rng = np.random.default_rng(20261212)
        pulls, naive = [], []
        for _ in range(200):
            x, w = efficiency_sample(self.fitter, rng)
            r = self.fitter.weighted_fit(x, w, 0.0, 10.0, TRUTH)
            if r["problems"]:
                continue
            d = r["parameters"]["n_sig"] - TRUTH["n_sig"]
            pulls.append(d / r["errors"]["n_sig"])
            naive.append(d / r["errors_naive"]["n_sig"])
        self.assertGreaterEqual(len(pulls), 190)
        self.assertTrue(0.85 <= np.std(pulls, ddof=1) <= 1.15, np.std(pulls, ddof=1))
        self.assertLess(abs(np.mean(pulls)), 0.25)
        self.assertGreater(np.std(naive, ddof=1), 1.2)

    def test_sweights_asymptotic(self):
        rng = np.random.default_rng(20261213)
        pulls = []
        for _ in range(150):
            x, F, ns = sweight_sample(self.fitter, rng)
            start = {"n_sig": 700.0, "n_bkg": 300.0, "mu": 5.0, "sigma": 0.4, "slope": -0.2}
            r = self.fitter.weighted_fit(x, None, 0.0, 10.0, start, "sweights", F, 0)
            if r["problems"]:
                continue
            pulls.append((r["parameters"]["n_sig"] - 700.0) / r["errors"]["n_sig"])
        self.assertGreaterEqual(len(pulls), 140)
        self.assertTrue(0.85 <= np.std(pulls, ddof=1) <= 1.15, np.std(pulls, ddof=1))


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Cli(unittest.TestCase):
    def setUp(self):
        self.fitter = load("adapters/unbinned-fit/assets/unbinned_fit.py", "mod1_unbinned_fit_cli")
        rng = np.random.default_rng(5)
        self.x, self.w = efficiency_sample(self.fitter, rng)

    def run_cli(self, events, cfg, appl=None):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "d.json").write_text(json.dumps(events))
            (Path(td) / "c.json").write_text(json.dumps(cfg))
            argv = ["weighted-fit", "--events", str(Path(td) / "d.json"), "--config", str(Path(td) / "c.json")]
            if appl is not None:
                (Path(td) / "a.json").write_text(json.dumps(appl))
                argv += ["--applicability", str(Path(td) / "a.json")]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = self.fitter.main(argv)
        return code, json.loads(buf.getvalue())

    def test_known_weights(self):
        code, out = self.run_cli({"x": self.x.tolist(), "w": self.w.tolist()}, CFG)
        self.assertEqual(code, 0, out)
        led = {i["name"]: i for i in out["assumption_ledger"]}
        self.assertEqual(led["weights-declared"]["result"], "pass")
        self.assertEqual(led["fit-converged"]["result"], "pass")
        self.assertNotIn("profile_interval", out)
        self.assertIn("sandwich", out["covariance_method"])

    def test_undeclared_kind_rejected(self):
        cfg = dict(CFG)
        cfg.pop("weights")
        code, out = self.run_cli({"x": self.x.tolist(), "w": self.w.tolist()}, cfg)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("weights-declared", out["reason"])

    def test_malformed_inputs_rejected(self):
        self.assertEqual(self.run_cli({"x": self.x.tolist(), "w": self.w.tolist()[:-1]}, CFG)[0], 2)
        cfg = {**CFG, "weights": {"kind": "sweights"}}
        self.assertEqual(self.run_cli({"x": self.x.tolist()}, cfg)[0], 2)
        self.assertEqual(self.run_cli({"x": self.x.tolist(), "discriminant": [[1.0]] * self.x.size}, cfg)[0], 2)

    def test_sweights_factorization_declared(self):
        rng = np.random.default_rng(6)
        x, F, _ = sweight_sample(self.fitter, rng)
        cfg = {"range": [0.0, 10.0], "truth": {"n_sig": 700.0, "n_bkg": 300.0, "mu": 5.0, "sigma": 0.4, "slope": -0.2},
               "weights": {"kind": "sweights", "component": 0}}
        code, out = self.run_cli({"x": x.tolist(), "discriminant": F.tolist()}, cfg)
        led = {i["name"]: i for i in out["assumption_ledger"]}
        self.assertEqual((code, led["sweights-factorization"]["action"]), (0, "warned"))
        appl = {"declarations": [{"name": "sweights-factorization", "justification": "independent by construction"}]}
        code, out = self.run_cli({"x": x.tolist(), "discriminant": F.tolist()}, cfg, appl)
        led = {i["name"]: i for i in out["assumption_ledger"]}
        self.assertEqual((led["sweights-factorization"]["result"], led["sweights-factorization"]["action"]),
                         ("not-checked", "declared"))
        self.assertIn("Langenbruch", out["covariance_method"])

    def test_only_a_missing_declaration_is_incomplete(self):
        # review r1 N1: exit 3 for applicability.DeclarationMissing only; other runtime errors are not swallowed
        from core.stats.applicability import DeclarationMissing
        orig = self.fitter.run_weighted
        events = {"x": self.x.tolist(), "w": self.w.tolist()}
        try:
            def missing(*a, **k):
                raise DeclarationMissing("probe")
            self.fitter.run_weighted = missing
            self.assertEqual(self.run_cli(events, CFG), (3, {"status": "incomplete", "reason": "probe"}))

            def other(*a, **k):
                raise NotImplementedError("probe")
            self.fitter.run_weighted = other
            with self.assertRaises(NotImplementedError):
                self.run_cli(events, CFG)
        finally:
            self.fitter.run_weighted = orig

    def test_declarations_equal_the_contract(self):
        from core.stats import applicability as ap
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "unbinned_fit.json").read_text())
        table = ap.table()["entries"][self.fitter.ENTRY]
        self.assertEqual(sorted(table), ["weighted-fit"])
        self.assertEqual(contract["operations"][0]["applicability"], table["weighted-fit"])


if __name__ == "__main__":
    unittest.main()
