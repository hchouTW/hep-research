"""hep-statistics TST-5: look_elsewhere_2d.py (global significance of a 2D scan: the Vitells-Gross Euler-characteristic
expansion and brute-force toys) and its applicability conditions, routes and ledger. SYNTHETIC.

Oracle: on stationary Gaussian chi2 fields the euler operation gives the expansion of core/stats/euler_characteristic.py
with the coefficients fitted from the toy fields, and brute gives k/n of the toy maxima. Negative benchmarks: a
chi-bar-square field, a coarse grid, a low-count field and a global p above 0.1 route to brute; too few toys leave the
toy check undecided (incomplete); a failing toy check switches to the toy result; malformed inputs are rejected.
Ledger: every condition is recorded with its action; the declaration toys-under-null lifts the warning.
Downstream (spec 7.1 part 4): the CLI output goes through result_artifact.py build into a statistical-result artifact
and through contracts.validate.publication_gate; the ledger arrives unchanged and the gate summary lists exactly the
items that are not a plain pass (toys-under-null declared, or warned when undeclared). result_artifact.build does not
copy trials_method into extension.significance (as for the 1D tool; review r3 N-e), so that is not asserted.
"""
import contextlib
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

import look_elsewhere_2d as le2  # noqa: E402
from core.stats import euler_characteristic as ec  # noqa: E402
from contracts.validate import publication_gate, validate_artifact  # noqa: E402


def gaussian_fields(rng, n, size, width, pad=12):
    tot = size + 2 * pad
    k1 = np.fft.fftfreq(tot) * 2 * np.pi
    k2 = np.fft.rfftfreq(tot) * 2 * np.pi
    kern = np.exp(-0.5 * width * width * (k1[:, None] ** 2 + k2[None, :] ** 2))
    real = np.fft.irfft2(kern, s=(tot, tot))
    z = rng.standard_normal((n, tot, tot))
    return np.fft.irfft2(np.fft.rfft2(z) * kern, s=(tot, tot))[:, pad:pad + size, pad:pad + size] / \
        math.sqrt(float(np.sum(real * real)))


RNG = np.random.default_rng(7)
X1 = gaussian_fields(RNG, 400, 30, 2.5)
X2 = gaussian_fields(RNG, 400, 30, 2.5)
CHI2_1 = X1 ** 2
CHI2_2 = X1 ** 2 + X2 ** 2
DECLARE = {"declarations": [{"name": "toys-under-null", "justification": "background-only repetitions of the scan"}]}


def call(cmd, doc, applicability=None, npy=None):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "in.json"
        if npy is not None:
            np.save(Path(d) / "fields.npy", npy)
        p.write_text(json.dumps(doc))
        argv = [cmd, "--input", str(p)]
        if applicability is not None:
            a = Path(d) / "app.json"
            a.write_text(json.dumps(applicability))
            argv += ["--applicability", str(a)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = le2.main(argv)
        return code, json.loads(buf.getvalue())


def doc_for(fields, observed, null=None, **extra):
    return {"local_null": null or {"kind": "chi2", "dof": 1}, "observed_max": observed, "toy_fields": fields.tolist(),
            **extra}


def ledger(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


class EulerOperation(unittest.TestCase):
    def test_expansion_on_a_chi2_1_field(self):
        maxima = np.sort(CHI2_1.reshape(400, -1).max(axis=1))
        u = float(maxima[-12])  # toy p about 0.03
        code, out = call("euler", doc_for(CHI2_1, u, levels=[u]), DECLARE)
        self.assertEqual(code, 0, out)
        self.assertEqual((out["method"], out["trials_method"], out["status"]), ("euler", "euler-characteristic", "ok"))
        coef = ec.fit_coefficients(ec.euler_samples(CHI2_1, [1.0, 2.0]), [1.0, 2.0], {"kind": "chi2", "dof": 1})
        p, s = ec.global_p(u, coef)
        self.assertAlmostEqual(out["global_p"], max(p, out["local_p"]), places=12)
        self.assertAlmostEqual(out["global_p_error"], s, places=12)
        self.assertAlmostEqual(out["coefficients"]["n2"], coef["n2"], places=10)
        self.assertAlmostEqual(out["local_p"], ec.chi2_sf(u, 1), places=14)
        self.assertAlmostEqual(out["trials_factor"], out["global_p"] / out["local_p"], places=10)
        self.assertEqual(out["brute"]["toys"], 400)
        led = ledger(out)
        for name in ("local-null-covered", "grid-resolution", "local-null-marginal", "coefficients-identified",
                     "global-p-range"):
            self.assertEqual((led[name]["result"], led[name]["action"]), ("pass", "none"), name)
        self.assertEqual(led["expansion-toy-check"]["action"], "none")
        self.assertEqual(led["toys-under-null"]["action"], "declared")
        self.assertNotIn("warnings", out)
        # r1 N1 wiring (review r2 N-r2-6): 12 toys reach u, so the run-time check is at the observed statistic
        self.assertEqual((out["checks"]["toy_check"]["at"], out["checks"]["toy_check"]["level"]), ("observed", u))

    def test_undeclared_toys_warn(self):
        u = float(np.sort(CHI2_1.reshape(400, -1).max(axis=1))[-12])
        code, out = call("euler", doc_for(CHI2_1, u))
        self.assertEqual(code, 0)
        self.assertEqual(ledger(out)["toys-under-null"]["action"], "warned")
        self.assertTrue(any(w.startswith("toys-under-null") for w in out["warnings"]))

    def test_chi2_2_field_uses_the_s2_form(self):
        u = float(np.sort(CHI2_2.reshape(400, -1).max(axis=1))[-12])
        code, out = call("euler", doc_for(CHI2_2, u, {"kind": "chi2", "dof": 2}), DECLARE)
        self.assertEqual((code, out["method"]), (0, "euler"), out)
        self.assertEqual(out["local_null"], {"kind": "chi2", "dof": 2})
        self.assertAlmostEqual(out["local_p"], math.exp(-u / 2), places=14)
        # declared as chi2_1, the same field fails its marginal check and routes to toys (never the s = 1 form)
        code, out = call("euler", doc_for(CHI2_2, u, {"kind": "chi2", "dof": 1}), DECLARE)
        self.assertEqual((out["method"], out["trials_method"]), ("brute", "toys"))
        self.assertEqual(ledger(out)["local-null-marginal"]["action"], "method-switched")

    def test_npy_input_and_observed_field(self):
        obs = CHI2_1[0]
        code, out = call("euler", {"local_null": {"kind": "chi2", "dof": 1}, "observed_field": obs.tolist(),
                                   "toy_fields_npy": "fields.npy", "axes": ["mass", "width"]}, DECLARE, npy=CHI2_1)
        self.assertIn(code, (0, 3))
        self.assertAlmostEqual(out["observed_max"], float(obs.max()), places=12)
        self.assertEqual(set(out["observed_at"]), {"mass", "width"})


class Routes(unittest.TestCase):
    def test_chi_bar_square_field_routes(self):
        code, out = call("euler", doc_for(CHI2_2, 12.0, {"kind": "one-sided-chi2", "dof": 2}), DECLARE)
        self.assertEqual((out["method"], out["trials_method"]), ("brute", "toys"))
        item = ledger(out)["local-null-covered"]
        self.assertEqual((item["action"], item["method_switched_to"]), ("method-switched", "brute"))
        self.assertIsNone(out["local_p"])

    def test_coarse_grid_routes(self):
        white = np.random.default_rng(3).standard_normal((300, 20, 20)) ** 2
        code, out = call("euler", doc_for(white, 20.0), DECLARE)
        self.assertEqual(out["method"], "brute")
        self.assertEqual(ledger(out)["grid-resolution"]["action"], "method-switched")

    def test_low_count_field_routes(self):
        """q0 of a sliding-window count (12 x 12 window, expected background 2 per window): far from the half chi2 at
        the fitting levels, while neighbouring windows share most events (the grid check passes)."""
        rng = np.random.default_rng(4)
        w, size, b = 12, 30, 2.0
        cells = rng.poisson(b / (w * w), size=(300, size + w, size + w)).astype(float)
        c = np.cumsum(np.cumsum(np.pad(cells, ((0, 0), (1, 0), (1, 0))), axis=1), axis=2)
        n = c[:, w:, w:] - c[:, :-w, w:] - c[:, w:, :-w] + c[:, :-w, :-w]
        n = n[:, :size, :size]
        q0 = np.where(n > b, 2 * (n * np.log(np.where(n > 0, n, 1) / b) - (n - b)), 0.0)
        code, out = call("euler", doc_for(q0, 9.0, {"kind": "q0"}), DECLARE)
        self.assertEqual(out["method"], "brute", ledger(out))
        self.assertEqual(ledger(out)["local-null-marginal"]["action"], "method-switched")

    def test_large_global_p_routes(self):
        code, out = call("euler", doc_for(CHI2_1, 4.0), DECLARE)
        self.assertEqual(out["method"], "brute")
        self.assertEqual(ledger(out)["global-p-range"]["action"], "method-switched")
        self.assertAlmostEqual(out["global_p"], out["brute"]["global_p"], places=15)

    def test_too_few_toys_is_incomplete(self):
        code, out = call("euler", doc_for(CHI2_1[:60], 12.0), DECLARE)
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertIn("calibration-undecided", out["incomplete_reasons"])
        self.assertIsNone(out["global_p"])

    def test_failing_toy_check_switches_to_toys(self):
        real = ec.toy_check
        try:
            ec.toy_check = lambda maxima, coef, null=None, observed=None: {"outcome": "fails", "verdict": "forced", "tolerance": 0.2,
                                                            "toy_p": 0.05}
            u = float(np.sort(CHI2_1.reshape(400, -1).max(axis=1))[-12])
            code, out = call("euler", doc_for(CHI2_1, u), DECLARE)
        finally:
            ec.toy_check = real
        self.assertEqual((code, out["method"]), (0, "brute"))
        item = ledger(out)["expansion-toy-check"]
        self.assertEqual((item["action"], item["method_switched_to"]), ("method-switched", "brute"))


class BruteOperation(unittest.TestCase):
    def test_fraction_of_toy_maxima(self):
        maxima = CHI2_1.reshape(400, -1).max(axis=1)
        u = float(np.sort(maxima)[-40])
        code, out = call("brute", doc_for(CHI2_1, u), DECLARE)
        self.assertEqual((code, out["trials_method"]), (0, "toys"))
        self.assertEqual(out["global_p"], np.sum(maxima >= u - 1e-12) / 400)

    def test_no_exceedance_is_a_bound(self):
        code, out = call("brute", doc_for(CHI2_1, 1e3), DECLARE)
        self.assertEqual(code, 0)
        self.assertIsNone(out["global_p"])
        self.assertGreater(out["global_p_upper_95"], 0)
        self.assertEqual(ledger(out)["observed-within-toy-reach"]["action"], "warned")


class Rejections(unittest.TestCase):
    def test_malformed_inputs(self):
        good = doc_for(CHI2_1[:5], 3.0)
        bad = [dict(good, toy_fields=[[[1.0, 2.0]]]), dict(good, toy_fields=(-CHI2_1[:5]).tolist()),
               dict(good, thresholds=[2.0, 1.0]), dict(good, thresholds=[1.0]), dict(good, observed_max=-1),
               dict(good, toy_fields_npy="x.npy"), dict(good, extra=1), dict(good, local_null={"kind": "z"}),
               {k: v for k, v in good.items() if k != "observed_max"}, dict(good, toy_fields=CHI2_1[:1].tolist())]
        for d in bad:
            with self.subTest(d=sorted(d)):
                code, out = call("euler", d)
                self.assertEqual((code, out["status"]), (2, "rejected"), out)


if __name__ == "__main__":
    unittest.main()


def load_result_artifact():
    spec = importlib.util.spec_from_file_location("tst5_result_artifact",
                                                  ROOT / "skills" / "hep-statistics" / "scripts" / "result_artifact.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class DownstreamPropagation(unittest.TestCase):
    """Spec 7.1 part 4 (review r3 C2): the ledger reaches the artifact and the publication gate unchanged."""

    @classmethod
    def setUpClass(cls):
        cls.ra = load_result_artifact()

    def artifact(self, out):
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="q0",
                            coverage_check="not-checked", coverage_method="not studied (TST-5 ledger probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="tst5-ledger",
                            objective="TST-5", created="2026-12-10")
        return self.ra.build(out, a, None)

    def test_ledger_reaches_the_artifact_and_the_gate(self):
        maxima = np.sort(CHI2_1.reshape(400, -1).max(axis=1))
        u = float(maxima[-12])
        for applicability, action in ((DECLARE, "declared"), (None, "warned")):
            with self.subTest(action=action):
                code, out = call("euler", doc_for(CHI2_1, u, levels=[u]), applicability)
                self.assertEqual(code, 0, out)
                art = self.artifact(out)
                self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                                 json.dumps(out["assumption_ledger"], sort_keys=True))
                report = validate_artifact(art)
                self.assertTrue(report.ok, [f.code for f in report.findings])
                gate = publication_gate(art)
                summary = {(i["source"], i["name"]): i.get("action") for i in gate["ledger_summary"]}
                plain = {(i["source"], i["name"]) for i in out["assumption_ledger"]
                         if i["result"] == "pass" and i["action"] == "none" and not isinstance(i.get("override"), dict)
                         and not i.get("summary") and not i.get("optional")}
                self.assertEqual(set(summary), {(i["source"], i["name"]) for i in out["assumption_ledger"]} - plain)
                self.assertEqual(summary, {("applicability:euler-characteristic-2d", "toys-under-null"): action})
